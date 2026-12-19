from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.role import role_controller
from app.core.ctx import CTX_USER_ID
from app.core.data_scope import invalidate_permission_cache
from app.core.database import get_session
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.admin import Dept, User, user_role
from app.models.base import orm_to_dict
from app.models.enums import DataScope, OperateType
from app.schemas.base import Success, SuccessExtra

router = APIRouter()


class RoleDataScopeUpdate(BaseModel):
    """更新角色数据权限范围入参模型。"""

    role_id: int = Field(..., validation_alias=AliasChoices("role_id", "id"), description="角色ID")
    data_scope: DataScope = Field(..., description="数据范围(1全部 2自定 3本部门 4本部门及以下 5仅本人)")
    data_scope_dept_ids: Optional[list[int]] = Field(default=None, description="自定义数据权限部门ID列表")


class RoleMembersIn(BaseModel):
    """批量增删角色成员入参模型。"""

    role_id: int = Field(..., description="角色ID")
    user_ids: list[int] = Field(..., min_length=1, description="用户ID列表")


@router.post("/data_scope", summary="更新角色数据权限")
async def update_role_data_scope(
    body: RoleDataScopeUpdate,
    session: AsyncSession = Depends(get_session),
):
    role_obj = await role_controller.get(session, id=body.role_id)
    before_snapshot = orm_to_dict(role_obj)

    if body.data_scope == DataScope.CUSTOM:
        unique_dept_ids = list(dict.fromkeys(body.data_scope_dept_ids or []))
        if unique_dept_ids:
            existing_dept_ids = set(
                (
                    await session.scalars(
                        select(Dept.id).where(Dept.id.in_(unique_dept_ids), Dept.deleted_at.is_(None))
                    )
                ).all()
            )
            missing_dept_ids = [dept_id for dept_id in unique_dept_ids if dept_id not in existing_dept_ids]
            if missing_dept_ids:
                raise HTTPException(status_code=400, detail=f"部门不存在: {missing_dept_ids}")
        role_obj.data_scope_dept_ids = unique_dept_ids
    else:
        role_obj.data_scope_dept_ids = None

    role_obj.data_scope = int(body.data_scope)
    current_user_id = CTX_USER_ID.get() or None
    if current_user_id is not None:
        role_obj.updated_by = current_user_id

    await session.flush()
    await session.refresh(role_obj)
    after_snapshot = orm_to_dict(role_obj)
    await record_operate_log(
        session,
        type="role",
        sub_type=OperateType.GRANT,
        biz_id=role_obj.id,
        action=f"更新角色 {role_obj.name} 数据权限范围为 {int(body.data_scope)}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    await session.refresh(role_obj)
    return Success(msg="Updated Successfully", data=orm_to_dict(role_obj))


@router.get("/members", summary="分页查看角色成员")
async def list_role_members(
    role_id: int = Query(..., description="角色ID"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    username: str = Query("", description="用户名关键字"),
    status: Optional[int] = Query(None, description="用户状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    await role_controller.get(session, id=role_id)

    where_clauses = [user_role.c.role_id == role_id, User.deleted_at.is_(None)]
    if username:
        where_clauses.append(User.username.contains(username))
    if status is not None:
        where_clauses.append(User.status == status)

    count_stmt = (
        select(func.count()).select_from(User).join(user_role, User.id == user_role.c.user_id).where(*where_clauses)
    )
    total = int((await session.scalar(count_stmt)) or 0)

    stmt = (
        select(User)
        .join(user_role, User.id == user_role.c.user_id)
        .where(*where_clauses)
        .order_by(User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    users = list((await session.scalars(stmt)).all())

    dept_ids = {user.dept_id for user in users if user.dept_id}
    dept_map: dict[int, dict] = {}
    if dept_ids:
        depts = (await session.scalars(select(Dept).where(Dept.id.in_(dept_ids), Dept.deleted_at.is_(None)))).all()
        dept_map = {dept.id: orm_to_dict(dept) for dept in depts}

    data = []
    for user in users:
        item = orm_to_dict(user, exclude_fields=["password"])
        cur_dept_id = item.get("dept_id")
        item["dept"] = dept_map.get(cur_dept_id, {}) if cur_dept_id else {}
        data.append(item)

    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.post("/members/add", summary="批量绑定用户到角色")
async def add_role_members(
    body: RoleMembersIn,
    session: AsyncSession = Depends(get_session),
):
    await role_controller.get(session, id=body.role_id)
    unique_user_ids = list(dict.fromkeys(body.user_ids))

    existing_user_ids = set(
        (await session.scalars(select(User.id).where(User.id.in_(unique_user_ids), User.deleted_at.is_(None)))).all()
    )
    missing_user_ids = [uid for uid in unique_user_ids if uid not in existing_user_ids]
    if missing_user_ids:
        raise HTTPException(status_code=400, detail=f"用户不存在: {missing_user_ids}")

    bound_user_ids = set(
        (
            await session.scalars(
                select(user_role.c.user_id).where(
                    user_role.c.role_id == body.role_id,
                    user_role.c.user_id.in_(unique_user_ids),
                )
            )
        ).all()
    )
    to_add = [uid for uid in unique_user_ids if uid not in bound_user_ids]
    if to_add:
        await session.execute(insert(user_role), [{"user_id": uid, "role_id": body.role_id} for uid in to_add])
    await record_operate_log(
        session,
        type="role",
        sub_type=OperateType.GRANT,
        biz_id=body.role_id,
        action=f"角色(id={body.role_id})批量绑定 {len(to_add)} 名成员",
        extra={"user_ids": to_add},
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="添加成功", data={"added_count": len(to_add)})


@router.post("/members/remove", summary="批量从角色移除用户")
async def remove_role_members(
    body: RoleMembersIn,
    session: AsyncSession = Depends(get_session),
):
    await role_controller.get(session, id=body.role_id)
    unique_user_ids = list(dict.fromkeys(body.user_ids))

    result = await session.execute(
        delete(user_role).where(
            user_role.c.role_id == body.role_id,
            user_role.c.user_id.in_(unique_user_ids),
        )
    )
    removed_count = int(result.rowcount or 0)
    await record_operate_log(
        session,
        type="role",
        sub_type=OperateType.GRANT,
        biz_id=body.role_id,
        action=f"角色(id={body.role_id})批量移除 {removed_count} 名成员",
        extra={"user_ids": unique_user_ids},
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="移除成功", data={"removed_count": removed_count})
