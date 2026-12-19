import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.dict import dict_data_controller, dict_type_controller
from app.core.database import get_session
from app.core.dependency import DependAuth, DependPermission
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.base import orm_to_dict
from app.models.dict import DictData, DictType
from app.models.enums import OperateType
from app.schemas.base import Success, SuccessExtra
from app.schemas.dicts import DictDataCreate, DictDataUpdate, DictTypeCreate, DictTypeUpdate

router = APIRouter()


@router.get("/type/list", summary="查看字典类型列表", dependencies=[DependPermission])
async def list_dict_type(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=200, description="每页数量"),
    keyword: Optional[str] = Query(None, description="名称或编码关键字"),
    name: Optional[str] = Query(None, description="字典名称"),
    type: Optional[str] = Query(None, description="字典类型编码"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if keyword:
        where_clauses.append(or_(DictType.name.contains(keyword), DictType.type.contains(keyword)))
    if name:
        where_clauses.append(DictType.name.contains(name))
    if type:
        where_clauses.append(DictType.type.contains(type))
    if status is not None:
        where_clauses.append(DictType.status == status)

    total, items = await dict_type_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[DictType.id],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/type/get", summary="查看字典类型详情", dependencies=[DependPermission])
async def get_dict_type(
    id: int = Query(..., description="字典类型ID"),
    session: AsyncSession = Depends(get_session),
):
    obj = await dict_type_controller.get(session, id=id)
    return Success(data=orm_to_dict(obj))


@router.post("/type/create", summary="创建字典类型", dependencies=[DependPermission])
async def create_dict_type(
    dict_in: DictTypeCreate,
    session: AsyncSession = Depends(get_session),
):
    created = await dict_type_controller.create_type(session, obj_in=dict_in)
    await record_operate_log(
        session,
        type="dict",
        sub_type=OperateType.CREATE,
        biz_id=created.id,
        action=f"创建字典类型 {created.name} ({created.type})",
    )
    await session.commit()
    return Success(msg="Created Successfully", data=orm_to_dict(created))


@router.post("/type/update", summary="更新字典类型", dependencies=[DependPermission])
async def update_dict_type(
    dict_in: DictTypeUpdate,
    session: AsyncSession = Depends(get_session),
):
    before_obj = await dict_type_controller.get(session, id=dict_in.id)
    before_snapshot = orm_to_dict(before_obj)
    updated = await dict_type_controller.update_type(session, obj_in=dict_in)
    after_snapshot = orm_to_dict(updated)
    await record_operate_log(
        session,
        type="dict",
        sub_type=OperateType.UPDATE,
        biz_id=updated.id,
        action=f"更新字典类型 {updated.name} ({updated.type})",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    return Success(msg="Updated Successfully")


@router.delete("/type/delete", summary="删除字典类型", dependencies=[DependPermission])
async def delete_dict_type(
    id: int = Query(..., description="字典类型ID"),
    session: AsyncSession = Depends(get_session),
):
    target = await dict_type_controller.get(session, id=id)
    await dict_type_controller.delete_type(session, id=id)
    await record_operate_log(
        session,
        type="dict",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除字典类型 {target.name} ({target.type})",
    )
    await session.commit()
    return Success(msg="Deleted Success")


@router.post("/refresh", summary="刷新数据字典缓存", dependencies=[DependPermission])
async def refresh_dict_cache(session: AsyncSession = Depends(get_session)):
    await dict_data_controller.refresh_cache(session)
    return Success(msg="刷新成功")


@router.get("/type/export", summary="导出字典类型CSV", dependencies=[DependPermission])
async def export_dict_types(
    keyword: Optional[str] = Query(None, description="名称或编码关键字"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    stmt = select(DictType).where(DictType.deleted_at.is_(None)).order_by(DictType.id)
    if keyword:
        stmt = stmt.where(or_(DictType.name.contains(keyword), DictType.type.contains(keyword)))
    if status is not None:
        stmt = stmt.where(DictType.status == status)

    rows = list((await session.scalars(stmt)).all())
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "字典名称", "字典类型", "状态", "是否内置", "备注", "创建时间"])
    for row in rows:
        data = orm_to_dict(row)
        writer.writerow(
            [
                data["id"],
                data["name"],
                data["type"],
                "正常" if data["status"] == 0 else "停用",
                "是" if data["is_builtin"] else "否",
                data["remark"] or "",
                data["created_at"],
            ]
        )

    await record_operate_log(
        session,
        type="dict",
        sub_type=OperateType.EXPORT,
        action=f"导出字典类型 CSV（{len(rows)} 条）",
    )
    await session.commit()
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="dict_types.csv"'},
    )


@router.get("/data/list", summary="查看字典项列表", dependencies=[DependPermission])
async def list_dict_data(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=200, description="每页数量"),
    dict_type: Optional[str] = Query(None, description="字典类型编码"),
    label: Optional[str] = Query(None, description="字典标签关键字"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if dict_type:
        where_clauses.append(DictData.dict_type == dict_type)
    if label:
        where_clauses.append(DictData.label.contains(label))
    if status is not None:
        where_clauses.append(DictData.status == status)

    total, items = await dict_data_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[DictData.sort, DictData.id],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/data/get", summary="查看字典项详情", dependencies=[DependPermission])
async def get_dict_data(
    id: int = Query(..., description="字典项ID"),
    session: AsyncSession = Depends(get_session),
):
    obj = await dict_data_controller.get(session, id=id)
    return Success(data=orm_to_dict(obj))


@router.post("/data/create", summary="创建字典项", dependencies=[DependPermission])
async def create_dict_data(
    data_in: DictDataCreate,
    session: AsyncSession = Depends(get_session),
):
    created = await dict_data_controller.create_data(session, obj_in=data_in)
    await record_operate_log(
        session,
        type="dict",
        sub_type=OperateType.CREATE,
        biz_id=created.id,
        action=f"创建字典项 {created.dict_type}: {created.label}={created.value}",
    )
    await session.commit()
    return Success(msg="Created Successfully", data=orm_to_dict(created))


@router.post("/data/update", summary="更新字典项", dependencies=[DependPermission])
async def update_dict_data(
    data_in: DictDataUpdate,
    session: AsyncSession = Depends(get_session),
):
    before_obj = await dict_data_controller.get(session, id=data_in.id)
    before_snapshot = orm_to_dict(before_obj)
    updated = await dict_data_controller.update_data(session, obj_in=data_in)
    after_snapshot = orm_to_dict(updated)
    await record_operate_log(
        session,
        type="dict",
        sub_type=OperateType.UPDATE,
        biz_id=updated.id,
        action=f"更新字典项 {updated.dict_type}: {updated.label}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    return Success(msg="Updated Successfully")


@router.delete("/data/delete", summary="删除字典项", dependencies=[DependPermission])
async def delete_dict_data(
    id: int = Query(..., description="字典项ID"),
    session: AsyncSession = Depends(get_session),
):
    target = await dict_data_controller.get(session, id=id)
    await dict_data_controller.delete_data(session, id=id)
    await record_operate_log(
        session,
        type="dict",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除字典项 {target.dict_type}: {target.label}",
    )
    await session.commit()
    return Success(msg="Deleted Success")


@router.get("/data/all", summary="获取全部启用字典分组", dependencies=[DependAuth])
async def get_all_dict_data(session: AsyncSession = Depends(get_session)):
    grouped = await dict_data_controller.get_all_enabled_grouped(session)
    return Success(data=grouped)
