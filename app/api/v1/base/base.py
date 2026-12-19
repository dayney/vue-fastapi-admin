import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers.session import (
    check_ip_access_control,
    check_login_lock,
    check_maintenance_mode,
    clear_login_failures,
    create_user_session,
    get_security_config,
    record_login_failure,
    record_login_log,
    revoke_user_sessions,
    validate_password_policy,
)
from app.controllers.user import user_controller
from app.core.captcha import verify_captcha
from app.core.ctx import CTX_CLIENT_IP, CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import AuthControl, DependAuth
from app.core.exceptions import NotFoundError
from app.core.rate_limit import rate_limit
from app.models.admin import Api, Menu, Role, User
from app.models.base import orm_to_dict
from app.models.enums import CommonStatus, LoginResult, LoginType, MenuType
from app.schemas.base import Fail, Success
from app.schemas.login import AccessTokenOut, CredentialsSchema, JWTOut, RefreshTokenSchema
from app.schemas.users import UpdatePassword
from app.utils.jwt_utils import decode_token, issue_user_token
from app.utils.password import verify_password

router = APIRouter()


class LoginCredentialsSchema(CredentialsSchema):
    """登录入参模型（扩展可选图形验证码字段）。"""

    captcha_id: Optional[str] = None
    captcha_code: Optional[str] = None


class LoginJWTOut(JWTOut):
    """登录成功返回模型（含首次登录强制改密标记）。"""

    must_change_password: bool = False


@router.post(
    "/access_token",
    summary="获取token",
    dependencies=[rate_limit("login", limit=60, window_seconds=60)],
)
async def login_access_token(
    credentials: LoginCredentialsSchema,
    session: AsyncSession = Depends(get_session),
):
    """校验 IP 黑白名单、验证码、登录锁、用户名密码与维护模式，签发带 session_id 的双令牌并写入登录日志。"""
    try:
        await check_ip_access_control(session, CTX_CLIENT_IP.get())
    except HTTPException as exc:
        await record_login_log(
            session,
            log_type=LoginType.LOGIN,
            username=credentials.username,
            result=LoginResult.BAD_CREDENTIALS,
            fail_reason=str(exc.detail),
        )
        await session.commit()
        raise

    captcha_enabled = bool(await get_security_config(session, "security.captcha_enabled"))
    if captcha_enabled:
        try:
            await verify_captcha(session, credentials.captcha_id or "", credentials.captcha_code or "")
        except HTTPException as exc:
            await record_login_log(
                session,
                log_type=LoginType.LOGIN,
                username=credentials.username,
                result=LoginResult.CAPTCHA_ERROR,
                fail_reason=str(exc.detail),
            )
            await session.commit()
            raise

    try:
        await check_login_lock(session, credentials.username)
    except HTTPException as exc:
        await record_login_log(
            session,
            log_type=LoginType.LOGIN,
            username=credentials.username,
            result=LoginResult.USER_LOCKED,
            fail_reason=str(exc.detail),
        )
        await session.commit()
        raise

    user = await user_controller.get_by_username(session, credentials.username)
    if not user:
        await record_login_failure(session, credentials.username)
        await record_login_log(
            session,
            log_type=LoginType.LOGIN,
            username=credentials.username,
            result=LoginResult.BAD_CREDENTIALS,
            fail_reason="无效的用户名",
        )
        await session.commit()
        raise HTTPException(status_code=400, detail="无效的用户名")

    if not user.password or not verify_password(credentials.password, user.password):
        await record_login_failure(session, credentials.username)
        await record_login_log(
            session,
            log_type=LoginType.LOGIN,
            user_id=user.id,
            username=user.username,
            result=LoginResult.BAD_CREDENTIALS,
            fail_reason="密码错误!",
        )
        await session.commit()
        raise HTTPException(status_code=400, detail="密码错误!")

    if user.status != CommonStatus.NORMAL.value:
        await record_login_log(
            session,
            log_type=LoginType.LOGIN,
            user_id=user.id,
            username=user.username,
            result=LoginResult.USER_DISABLED,
            fail_reason="用户已被禁用",
        )
        await session.commit()
        raise HTTPException(status_code=400, detail="用户已被禁用")

    if user.expire_at is not None and user.expire_at <= datetime.now(timezone.utc):
        await record_login_log(
            session,
            log_type=LoginType.LOGIN,
            user_id=user.id,
            username=user.username,
            result=LoginResult.USER_EXPIRED,
            fail_reason="账号已过期",
        )
        await session.commit()
        raise HTTPException(status_code=400, detail="账号已过期")

    try:
        await check_maintenance_mode(session, user)
    except HTTPException as exc:
        await record_login_log(
            session,
            log_type=LoginType.LOGIN,
            user_id=user.id,
            username=user.username,
            result=LoginResult.MAINTENANCE,
            fail_reason=str(exc.detail),
        )
        await session.commit()
        raise

    session_id = secrets.token_hex(16)
    access_token = issue_user_token(user=user, token_type="access", session_id=session_id)
    refresh_token = issue_user_token(user=user, token_type="refresh", session_id=session_id)
    await create_user_session(
        session,
        user=user,
        session_id=session_id,
        refresh_token=refresh_token,
    )
    await clear_login_failures(session, user.username)
    await user_controller.update_last_login(session, user.id, client_ip=CTX_CLIENT_IP.get())
    await record_login_log(
        session,
        log_type=LoginType.LOGIN,
        user_id=user.id,
        username=user.username,
        result=LoginResult.SUCCESS,
    )
    await session.commit()

    expire_days = int(await get_security_config(session, "security.password_expire_days"))
    must_change = bool(user.must_change_password)
    if not must_change and expire_days > 0:
        anchor_time = user.password_updated_at or user.created_at
        if anchor_time is not None and anchor_time + timedelta(days=expire_days) <= datetime.now(timezone.utc):
            must_change = True

    data = LoginJWTOut(
        access_token=access_token,
        refresh_token=refresh_token,
        username=user.username,
        must_change_password=must_change,
    )
    return Success(data=data.model_dump())


@router.post("/refresh_token", summary="刷新token")
async def refresh_access_token(
    req_in: RefreshTokenSchema,
    session: AsyncSession = Depends(get_session),
):
    """校验合法且未过期、未吊销的 refresh_token 及对应服务端会话，重新签发 access_token。"""
    user = await AuthControl.verify_token_user(session, req_in.refresh_token, expected_type="refresh", touch=True)
    decode_data = decode_token(req_in.refresh_token, expected_type="refresh")
    session_id = decode_data.get("session_id")
    data = AccessTokenOut(
        access_token=issue_user_token(user=user, token_type="access", session_id=session_id),
    )
    return Success(data=data.model_dump())


@router.get("/userinfo", summary="查看用户信息", dependencies=[DependAuth])
async def get_userinfo(session: AsyncSession = Depends(get_session)):
    user_id = CTX_USER_ID.get()
    user_obj = await user_controller.get(session, id=user_id, options=(selectinload(User.roles),))
    data = orm_to_dict(user_obj, exclude_fields=["password"])
    data["roles"] = [orm_to_dict(role) for role in user_obj.roles if role.deleted_at is None]
    data["avatar"] = f"/api/v1/file/public/{user_obj.avatar_file_id}" if user_obj.avatar_file_id else ""
    data["preferences"] = user_obj.preferences or {}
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
    user.password = await validate_password_policy(session, user, req_in.new_password, record_history=True)
    user.must_change_password = False
    user.password_updated_at = datetime.now(timezone.utc)
    user.token_version = (user.token_version or 1) + 1
    await revoke_user_sessions(session, user_id=user.id)
    await session.commit()
    return Success(msg="修改成功")
