from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.api import api_controller
from app.core.data_scope import invalidate_permission_cache
from app.core.database import get_session
from app.models.admin import Api
from app.models.base import orm_to_dict
from app.schemas.apis import ApiCreate, ApiUpdate
from app.schemas.base import Success, SuccessExtra

router = APIRouter()


@router.get("/list", summary="查看API列表")
async def list_api(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    path: Optional[str] = Query(None, description="API路径"),
    summary: Optional[str] = Query(None, description="API简介"),
    tags: Optional[str] = Query(None, description="API模块"),
    is_public: Optional[bool] = Query(None, description="是否免权限"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if path:
        where_clauses.append(Api.path.contains(path))
    if summary:
        where_clauses.append(Api.summary.contains(summary))
    if tags:
        where_clauses.append(Api.tags.contains(tags))
    if is_public is not None:
        where_clauses.append(Api.is_public.is_(is_public))

    total, api_objs = await api_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[Api.tags, Api.id],
    )
    data = [orm_to_dict(obj) for obj in api_objs]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看Api")
async def get_api(
    id: int = Query(..., description="Api"),
    session: AsyncSession = Depends(get_session),
):
    api_obj = await api_controller.get(session, id=id)
    data = orm_to_dict(api_obj)
    return Success(data=data)


@router.post("/create", summary="创建Api")
async def create_api(
    api_in: ApiCreate,
    session: AsyncSession = Depends(get_session),
):
    await api_controller.create(session, obj_in=api_in)
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新Api")
async def update_api(
    api_in: ApiUpdate,
    session: AsyncSession = Depends(get_session),
):
    await api_controller.update(session, id=api_in.id, obj_in=api_in)
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Update Successfully")


@router.delete("/delete", summary="删除Api")
async def delete_api(
    api_id: int = Query(..., description="ApiID"),
    session: AsyncSession = Depends(get_session),
):
    await api_controller.remove(session, id=api_id)
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Deleted Success")


@router.post("/refresh", summary="刷新API列表")
async def refresh_api(session: AsyncSession = Depends(get_session)):
    summary_stats = await api_controller.refresh_api(session)
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="OK", data=summary_stats)
