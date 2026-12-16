import logging

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers import role_controller
from app.core.database import get_session
from app.models.admin import Role
from app.models.base import orm_to_dict
from app.schemas.base import Success, SuccessExtra
from app.schemas.roles import RoleCreate, RoleUpdate, RoleUpdateMenusApis

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/list", summary="查看角色列表")
async def list_role(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    role_name: str = Query("", description="角色名称，用于查询"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = (Role.name.contains(role_name),) if role_name else ()
    total, role_objs = await role_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=(Role.id,),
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
    await role_controller.create(session, obj_in=role_in)
    await session.commit()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新角色")
async def update_role(
    role_in: RoleUpdate,
    session: AsyncSession = Depends(get_session),
):
    await role_controller.update(session, id=role_in.id, obj_in=role_in)
    await session.commit()
    return Success(msg="Updated Successfully")


@router.delete("/delete", summary="删除角色")
async def delete_role(
    role_id: int = Query(..., description="角色ID"),
    session: AsyncSession = Depends(get_session),
):
    await role_controller.remove(session, id=role_id)
    await session.commit()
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
    return Success(msg="Updated Successfully")
