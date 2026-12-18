from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers.user import user_controller
from app.core.ctx import CTX_CLIENT_IP, CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import AuthControl, DependAuth
from app.core.exceptions import NotFoundError
from app.models.admin import Api, Menu, Role, User
from app.models.base import orm_to_dict
from app.models.enums import CommonStatus, MenuType
from app.schemas.base import Fail, Success
from app.schemas.login import AccessTokenOut, CredentialsSchema, JWTOut, RefreshTokenSchema
from app.schemas.users import UpdatePassword
from app.utils.jwt_utils import issue_user_token
from app.utils.password import get_password_hash, verify_password

router = APIRouter()


@router.post("/access_token", summary="获取token")
async def login_access_token(
    credentials: CredentialsSchema,
    session: AsyncSession = Depends(get_session),
):
    """校验用户名密码并签发 access_token 与 refresh_token。"""
    user: User = await user_controller.authenticate(session, credentials)
    await user_controller.update_last_login(session, user.id, client_ip=CTX_CLIENT_IP.get())
    await session.commit()

    data = JWTOut(
        access_token=issue_user_token(user=user, token_type="access"),
        refresh_token=issue_user_token(user=user, token_type="refresh"),
        username=user.username,
    )
    return Success(data=data.model_dump())


@router.post("/refresh_token", summary="刷新token")
async def refresh_access_token(
    req_in: RefreshTokenSchema,
    session: AsyncSession = Depends(get_session),
):
    """校验合法且未过期的 refresh_token，为有效用户重新签发 access_token。"""
    user = await AuthControl.verify_token_user(session, req_in.refresh_token, expected_type="refresh")
    data = AccessTokenOut(
        access_token=issue_user_token(user=user, token_type="access"),
    )
    return Success(data=data.model_dump())


@router.get("/userinfo", summary="查看用户信息", dependencies=[DependAuth])
async def get_userinfo(session: AsyncSession = Depends(get_session)):
    user_id = CTX_USER_ID.get()
    user_obj = await user_controller.get(session, id=user_id)
    data = orm_to_dict(user_obj, exclude_fields=["password"])
    data["avatar"] = f"/api/v1/file/download/{user_obj.avatar_file_id}" if user_obj.avatar_file_id else ""
    return Success(data=data)


@router.get("/usermenu", summary="查看用户菜单", dependencies=[DependAuth])
async def get_user_menu(session: AsyncSession = Depends(get_session)):
    """返回当前用户已授权的侧边栏菜单树（严格过滤 button 与 tab 控件，支持无限级目录嵌套）。"""
    user_id = CTX_USER_ID.get()
    user_obj = await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.menus))
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    if user_obj is None:
        raise NotFoundError(f"User(id={user_id}) 不存在")

    allowed_types = (MenuType.CATALOG.value, MenuType.MENU.value)
    if user_obj.is_superuser:
        stmt = (
            select(Menu)
            .where(Menu.menu_type.in_(allowed_types), Menu.status == CommonStatus.NORMAL.value)
            .order_by(Menu.sort, Menu.id)
        )
        menus = list((await session.scalars(stmt)).all())
    else:
        menu_by_id: dict[int, Menu] = {}
        for role_obj in user_obj.roles:
            if role_obj.deleted_at is not None or role_obj.status != CommonStatus.NORMAL.value:
                continue
            for menu in role_obj.menus:
                if menu.menu_type in allowed_types and menu.status == CommonStatus.NORMAL.value:
                    menu_by_id[menu.id] = menu
        menus = sorted(menu_by_id.values(), key=lambda m: (m.sort, m.id))

    nodes_by_id: dict[int, dict[str, Any]] = {}
    for menu in menus:
        node = orm_to_dict(menu)
        node["children"] = []
        nodes_by_id[menu.id] = node

    res: list[dict[str, Any]] = []
    for menu in menus:
        node = nodes_by_id[menu.id]
        if menu.parent_id == 0:
            res.append(node)
        elif menu.parent_id in nodes_by_id:
            nodes_by_id[menu.parent_id]["children"].append(node)

    return Success(data=res)


@router.get("/userperms", summary="查看用户权限标识", dependencies=[DependAuth])
async def get_user_perms(session: AsyncSession = Depends(get_session)):
    """返回当前用户已授权的所有非空权限标识列表（覆盖 button、tab 与带 perms 的菜单）。"""
    user_id = CTX_USER_ID.get()
    user_obj = await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.menus))
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    if user_obj is None:
        raise NotFoundError(f"User(id={user_id}) 不存在")

    if user_obj.is_superuser:
        perms_rows = (
            await session.scalars(
                select(Menu.perms).where(Menu.perms.is_not(None), Menu.status == CommonStatus.NORMAL.value)
            )
        ).all()
        perms = sorted({perm for perm in perms_rows if perm})
    else:
        perms = sorted(
            {
                menu.perms
                for role_obj in user_obj.roles
                if role_obj.deleted_at is None and role_obj.status == CommonStatus.NORMAL.value
                for menu in role_obj.menus
                if menu.perms and menu.status == CommonStatus.NORMAL.value
            }
        )

    return Success(data=perms)


@router.get("/userapi", summary="查看用户API", dependencies=[DependAuth])
async def get_user_api(session: AsyncSession = Depends(get_session)):
    """返回当前用户已授权的后端 API 列表（用于后端鉴权诊断）。"""
    user_id = CTX_USER_ID.get()
    user_obj = await session.scalar(
        select(User)
        .options(
            selectinload(User.roles).selectinload(Role.apis),
            selectinload(User.roles).selectinload(Role.menus).selectinload(Menu.apis),
        )
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    if user_obj is None:
        raise NotFoundError(f"User(id={user_id}) 不存在")

    if user_obj.is_superuser:
        api_objs = (await session.scalars(select(Api))).all()
        apis = [api.method.lower() + api.path for api in api_objs]
        return Success(data=apis)

    public_apis = (await session.scalars(select(Api).where(Api.is_public.is_(True)))).all()
    api_set = {api.method.lower() + api.path for api in public_apis}
    for role_obj in user_obj.roles:
        if role_obj.deleted_at is not None or role_obj.status != CommonStatus.NORMAL.value:
            continue
        for api in role_obj.apis:
            api_set.add(api.method.lower() + api.path)
        for menu in role_obj.menus:
            if menu.status == CommonStatus.NORMAL.value:
                for api in menu.apis:
                    api_set.add(api.method.lower() + api.path)
    return Success(data=sorted(api_set))


@router.post("/update_password", summary="修改密码", dependencies=[DependAuth])
async def update_user_password(
    req_in: UpdatePassword,
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get()
    user = await user_controller.get(session, user_id)
    if not user.password or not verify_password(req_in.old_password, user.password):
        return Fail(msg="旧密码验证错误！")
    user.password = get_password_hash(req_in.new_password)
    user.must_change_password = False
    user.password_updated_at = datetime.now(timezone.utc)
    user.token_version = (user.token_version or 1) + 1
    await session.commit()
    return Success(msg="修改成功")
