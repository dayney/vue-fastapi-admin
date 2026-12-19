from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers import role_controller
from app.core.data_scope import invalidate_permission_cache
from app.core.database import get_session
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.admin import Role
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.schemas.base import Success, SuccessExtra
from app.schemas.roles import RoleCreate, RoleUpdate, RoleUpdateMenusApis

router = APIRouter()


@router.get("/list", summary="查看角色列表")
async def list_role(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    role_name: str = Query("", description="角色名称，用于查询"),
    code: str = Query("", description="角色编码"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if role_name:
        where_clauses.append(Role.name.contains(role_name))
    if code:
        where_clauses.append(Role.code.contains(code))
    if status is not None:
        where_clauses.append(Role.status == status)

    total, role_objs = await role_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=(Role.sort, Role.id),
    )
    data = [orm_to_dict(obj) for obj in role_objs]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看角色")
async def get_role(
    role_id: int = Query(..., description="角色ID"),
    session: AsyncSession = Depends(get_session),
):
    role_obj = await role_controller.get(session, id=role_id)
    return Success(data=orm_to_dict(role_obj))


@router.post("/create", summary="创建角色")
async def create_role(
    role_in: RoleCreate,
    session: AsyncSession = Depends(get_session),
):
    if await role_controller.is_exist(session, name=role_in.name):
        raise HTTPException(
            status_code=400,
            detail="The role with this rolename already exists in the system.",
        )
    if role_in.code and await role_controller.is_code_exist(session, code=role_in.code):
        raise HTTPException(status_code=400, detail=f"角色编码 '{role_in.code}' 已存在")
    created = await role_controller.create(session, obj_in=role_in)
    await record_operate_log(
        session,
        type="role",
        sub_type=OperateType.CREATE,
        biz_id=created.id,
        action=f"创建角色 {created.name}",
    )
    await session.commit()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新角色")
async def update_role(
    role_in: RoleUpdate,
    session: AsyncSession = Depends(get_session),
):
    role_obj = await role_controller.get(session, id=role_in.id)
    if role_obj.is_builtin and role_in.code is not None and role_in.code != role_obj.code:
        raise HTTPException(status_code=400, detail="内置角色不允许修改编码")
    if role_in.name is not None and await role_controller.is_exist(session, name=role_in.name, exclude_id=role_in.id):
        raise HTTPException(status_code=400, detail=f"角色名称 '{role_in.name}' 已存在")
    if role_in.code is not None and await role_controller.is_code_exist(
        session, code=role_in.code, exclude_id=role_in.id
    ):
        raise HTTPException(status_code=400, detail=f"角色编码 '{role_in.code}' 已存在")

    before_snapshot = orm_to_dict(role_obj)
    updated = await role_controller.update(session, id=role_in.id, obj_in=role_in)
    after_snapshot = orm_to_dict(updated)
    await record_operate_log(
        session,
        type="role",
        sub_type=OperateType.UPDATE,
        biz_id=updated.id,
        action=f"更新角色 {updated.name}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Updated Successfully")


@router.delete("/delete", summary="删除角色")
async def delete_role(
    role_id: int = Query(..., description="角色ID"),
    session: AsyncSession = Depends(get_session),
):
    role_obj = await role_controller.get(session, id=role_id)
    if role_obj.is_builtin:
        raise HTTPException(status_code=400, detail="内置角色不允许删除")
    await role_controller.remove(session, id=role_id)
    await record_operate_log(
        session,
        type="role",
        sub_type=OperateType.DELETE,
        biz_id=role_id,
        action=f"删除角色 {role_obj.name}",
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Deleted Success")


@router.get("/authorized", summary="查看角色权限")
async def get_role_authorized(
    id: int = Query(..., description="角色ID"),
    session: AsyncSession = Depends(get_session),
):
    role_obj = await role_controller.get(
        session,
        id=id,
        options=(selectinload(Role.menus), selectinload(Role.apis)),
    )
    data = orm_to_dict(role_obj, m2m_fields=["menus", "apis"])
    return Success(data=data)


@router.post("/authorized", summary="更新角色权限")
async def update_role_authorized(
    role_in: RoleUpdateMenusApis,
    session: AsyncSession = Depends(get_session),
):
    role_obj = await role_controller.get(
        session,
        id=role_in.id,
        options=(selectinload(Role.menus), selectinload(Role.apis)),
    )
    await role_controller.update_roles(
        session,
        role=role_obj,
        menu_ids=role_in.menu_ids,
        api_infos=role_in.api_infos,
    )
    await record_operate_log(
        session,
        type="role",
        sub_type=OperateType.GRANT,
        biz_id=role_obj.id,
        action=f"更新角色 {role_obj.name} 菜单与接口权限",
        extra={"menu_count": len(role_in.menu_ids), "api_count": len(role_in.api_infos)},
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Updated Successfully")
