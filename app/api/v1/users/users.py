from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers.session import revoke_user_sessions
from app.controllers.user import user_controller
from app.core.ctx import CTX_USER_ID
from app.core.data_scope import build_data_scope_filter, invalidate_permission_cache
from app.core.database import get_session
from app.core.dependency import DependAuth
from app.core.masking import has_sensitive_view_perm, mask_email, mask_phone
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.admin import Dept, User
from app.models.base import orm_to_dict
from app.models.enums import CommonStatus, OperateType
from app.schemas.base import Fail, Success, SuccessExtra
from app.schemas.users import ResetPasswordIn, UserCreate, UserUpdate

router = APIRouter()


async def _count_active_superusers(session: AsyncSession) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(User)
        .where(
            User.is_superuser.is_(True),
            User.status == CommonStatus.NORMAL.value,
            User.deleted_at.is_(None),
        )
    )
    return int(count or 0)


@router.get("/list", summary="查看用户列表")
async def list_user(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    username: str = Query("", description="用户名称，用于搜索"),
    email: str = Query("", description="邮箱地址"),
    phone: str = Query("", description="手机号"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    dept_id: Optional[int] = Query(None, description="部门ID"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if username:
        where_clauses.append(User.username.contains(username))
    if email:
        where_clauses.append(User.email.contains(email))
    if phone:
        where_clauses.append(User.phone.contains(phone))
    if status is not None:
        where_clauses.append(User.status == status)
    if dept_id is not None:
        where_clauses.append(User.dept_id == dept_id)

    scope_clauses = await build_data_scope_filter(session, current_user, dept_col=User.dept_id, user_col=User.id)
    where_clauses.extend(scope_clauses)

    total, user_objs = await user_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[User.id],
        options=[selectinload(User.roles), selectinload(User.posts)],
    )
    data = [orm_to_dict(u, exclude_fields=["password"], m2m_fields=["roles", "posts"]) for u in user_objs]

    dept_ids = {item["dept_id"] for item in data if item.get("dept_id")}
    dept_map: dict[int, dict] = {}
    if dept_ids:
        depts = (await session.scalars(select(Dept).where(Dept.id.in_(dept_ids), Dept.deleted_at.is_(None)))).all()
        dept_map = {dept.id: orm_to_dict(dept) for dept in depts}

    can_view_sensitive = await has_sensitive_view_perm(session, current_user)

    for item in data:
        cur_dept_id = item.pop("dept_id", None)
        item["dept"] = dept_map.get(cur_dept_id, {}) if cur_dept_id else {}
        item["roles"] = [r for r in item["roles"] if r.get("deleted_at") is None]
        item["posts"] = [p for p in item["posts"] if p.get("deleted_at") is None]
        item["post_ids"] = [p["id"] for p in item["posts"]]
        if not can_view_sensitive:
            item["phone"] = mask_phone(item.get("phone"))
            item["email"] = mask_email(item.get("email"))

    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看用户")
async def get_user(
    user_id: int = Query(..., description="用户ID"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    # ⚠️ [Bug Fix] 原逻辑未执行数据权限范围校验与敏感字段脱敏，存在按 ID 遍历越权读取跨部门用户明文风险。
    # 原因：仅依赖路由级 DependPermission，未复用 list_user 中的 build_data_scope_filter 与 has_sensitive_view_perm。
    # 修复：先确认目标用户存在，再校验数据权限（越权返回 403），并按敏感权限决定是否对 phone/email 脱敏。
    user_obj = await user_controller.get(
        session,
        id=user_id,
        options=(selectinload(User.roles), selectinload(User.posts)),
    )
    scope_clauses = await build_data_scope_filter(session, current_user, dept_col=User.dept_id, user_col=User.id)
    if scope_clauses:
        allowed_id = await session.scalar(
            select(User.id).where(User.id == user_id, User.deleted_at.is_(None), *scope_clauses).limit(1)
        )
        if allowed_id is None:
            raise HTTPException(status_code=403, detail="无权查看该用户数据")

    user_dict = orm_to_dict(user_obj, exclude_fields=["password"], m2m_fields=["roles", "posts"])
    user_dict["roles"] = [r for r in user_dict["roles"] if r.get("deleted_at") is None]
    user_dict["posts"] = [p for p in user_dict["posts"] if p.get("deleted_at") is None]
    user_dict["role_ids"] = [r["id"] for r in user_dict["roles"]]
    user_dict["post_ids"] = [p["id"] for p in user_dict["posts"]]
    if not await has_sensitive_view_perm(session, current_user):
        user_dict["phone"] = mask_phone(user_dict.get("phone"))
        user_dict["email"] = mask_email(user_dict.get("email"))
    return Success(data=user_dict)


@router.post("/create", summary="创建用户")
async def create_user(
    user_in: UserCreate,
    session: AsyncSession = Depends(get_session),
):
    if await user_controller.get_by_username(session, user_in.username):
        return Fail(code=400, msg="用户名已存在")
    if await user_controller.get_by_email(session, user_in.email):
        return Fail(code=400, msg="The user with this email already exists in the system.")
    new_user = await user_controller.create_user(session, obj_in=user_in)
    await user_controller.update_roles(session, new_user, user_in.role_ids or [])
    if user_in.post_ids:
        await user_controller.update_posts(session, new_user, user_in.post_ids)
    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.CREATE,
        biz_id=new_user.id,
        action=f"创建用户 {new_user.username}",
    )
    await session.commit()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新用户")
async def update_user(
    user_in: UserUpdate,
    session: AsyncSession = Depends(get_session),
):
    current_user_id = CTX_USER_ID.get()
    target_user = await user_controller.get(session, id=user_in.id)

    will_disable = user_in.status is not None and user_in.status != CommonStatus.NORMAL.value
    will_demote = user_in.is_superuser is False

    if user_in.id == current_user_id and will_disable:
        raise HTTPException(status_code=400, detail="不能停用当前登录用户")

    if target_user.is_superuser and target_user.status == CommonStatus.NORMAL.value and (will_disable or will_demote):
        if await _count_active_superusers(session) <= 1:
            raise HTTPException(status_code=400, detail="不能停用或降级最后一个处于启用状态的超级管理员")

    before_snapshot = orm_to_dict(target_user, exclude_fields=["password"])
    user = await user_controller.update(session, id=user_in.id, obj_in=user_in)
    if will_disable:
        user.token_version = (user.token_version or 1) + 1
        await revoke_user_sessions(session, user_id=user.id)
    if user_in.role_ids is not None:
        await user_controller.update_roles(session, user, user_in.role_ids)
    if user_in.post_ids is not None:
        await user_controller.update_posts(session, user, user_in.post_ids)
    await session.refresh(user)
    after_snapshot = orm_to_dict(user, exclude_fields=["password"])
    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.UPDATE,
        biz_id=user.id,
        action=f"更新用户 {user.username}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Updated Successfully")


@router.delete("/delete", summary="删除用户")
async def delete_user(
    user_id: int = Query(..., description="用户ID"),
    session: AsyncSession = Depends(get_session),
):
    current_user_id = CTX_USER_ID.get()
    if user_id == current_user_id:
        raise HTTPException(status_code=400, detail="不能删除当前登录用户")

    target_user = await user_controller.get(session, id=user_id)
    if target_user.is_superuser and target_user.status == CommonStatus.NORMAL.value:
        if await _count_active_superusers(session) <= 1:
            raise HTTPException(status_code=400, detail="不能删除最后一个处于启用状态的超级管理员")

    await revoke_user_sessions(session, user_id=user_id)
    await user_controller.remove(session, id=user_id)
    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.DELETE,
        biz_id=user_id,
        action=f"删除用户 {target_user.username}",
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Deleted Successfully")


@router.post("/reset_password", summary="重置密码")
async def reset_password(
    req_in: ResetPasswordIn,
    session: AsyncSession = Depends(get_session),
):
    new_password = await user_controller.reset_password(
        session,
        user_id=req_in.user_id,
        new_password=req_in.new_password,
    )
    await revoke_user_sessions(session, user_id=req_in.user_id)
    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.UPDATE,
        biz_id=req_in.user_id,
        action=f"重置用户(id={req_in.user_id})密码",
        user_id=CTX_USER_ID.get() or None,
    )
    await session.commit()
    return Success(msg="密码已重置", data={"new_password": new_password})
