from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.config import MASKED_VALUE, config_controller
from app.core.database import get_session
from app.core.dependency import DependPermission
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.base import orm_to_dict
from app.models.config import SysConfig
from app.models.enums import OperateType
from app.schemas.base import Success, SuccessExtra
from app.schemas.configs import ConfigCreate, ConfigUpdate

router = APIRouter()


@router.get("/list", summary="查看系统参数列表", dependencies=[DependPermission])
async def list_config(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=200, description="每页数量"),
    category: Optional[str] = Query(None, description="配置分类"),
    name: Optional[str] = Query(None, description="参数名称关键字"),
    config_key: Optional[str] = Query(None, description="参数键名关键字"),
    visible: Optional[bool] = Query(None, description="是否列表可见"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if category:
        where_clauses.append(SysConfig.category == category)
    if name:
        where_clauses.append(SysConfig.name.contains(name))
    if config_key:
        where_clauses.append(SysConfig.config_key.contains(config_key))
    if visible is not None:
        where_clauses.append(SysConfig.visible.is_(visible))

    total, items = await config_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[SysConfig.id],
    )
    data = []
    for obj in items:
        row = orm_to_dict(obj)
        if not obj.visible:
            row["value"] = MASKED_VALUE
        data.append(row)
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看系统参数详情", dependencies=[DependPermission])
async def get_config(
    id: int = Query(..., description="参数ID"),
    session: AsyncSession = Depends(get_session),
):
    obj = await config_controller.get(session, id=id)
    return Success(data=orm_to_dict(obj))


@router.post("/create", summary="创建系统参数", dependencies=[DependPermission])
async def create_config(
    config_in: ConfigCreate,
    session: AsyncSession = Depends(get_session),
):
    created = await config_controller.create_config(session, obj_in=config_in)
    await record_operate_log(
        session,
        type="config",
        sub_type=OperateType.CREATE,
        biz_id=created.id,
        action=f"创建参数配置 {created.config_key}",
    )
    await session.commit()
    return Success(msg="Created Successfully", data=orm_to_dict(created))


@router.post("/update", summary="更新系统参数", dependencies=[DependPermission])
async def update_config(
    config_in: ConfigUpdate,
    session: AsyncSession = Depends(get_session),
):
    before_obj = await config_controller.get(session, id=config_in.id)
    before_snapshot = orm_to_dict(before_obj)
    updated = await config_controller.update_config(session, obj_in=config_in)
    after_snapshot = orm_to_dict(updated)
    diff_extra = (
        compute_field_diff(before_snapshot, after_snapshot)
        if before_obj.visible
        else {"masked": True, "config_key": updated.config_key}
    )
    await record_operate_log(
        session,
        type="config",
        sub_type=OperateType.UPDATE,
        biz_id=updated.id,
        action=f"更新参数配置 {updated.config_key}",
        extra=diff_extra,
    )
    await session.commit()
    return Success(msg="Updated Successfully")


@router.delete("/delete", summary="删除系统参数", dependencies=[DependPermission])
async def delete_config(
    id: int = Query(..., description="参数ID"),
    session: AsyncSession = Depends(get_session),
):
    target = await config_controller.get(session, id=id)
    await config_controller.delete_config(session, id=id)
    await record_operate_log(
        session,
        type="config",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除参数配置 {target.config_key}",
    )
    await session.commit()
    return Success(msg="Deleted Success")


@router.post("/refresh", summary="刷新参数配置缓存", dependencies=[DependPermission])
async def refresh_config_cache():
    config_controller.invalidate_cache()
    return Success(msg="刷新成功")
