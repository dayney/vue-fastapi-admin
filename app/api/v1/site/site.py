from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.config import config_controller
from app.core.database import get_session
from app.core.dependency import DependPermission
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.enums import OperateType
from app.schemas.base import Success
from app.schemas.site import SiteConfigBatchUpdate

router = APIRouter()


@router.get("/public", summary="获取公开站点配置")
async def get_public_site_config(session: AsyncSession = Depends(get_session)):
    data = await config_controller.get_public_site_config(session)
    return Success(data=data)


@router.get("/config", summary="获取全部站点配置明细", dependencies=[DependPermission])
async def get_site_configs(session: AsyncSession = Depends(get_session)):
    data = await config_controller.get_site_configs(session)
    return Success(data=data)


@router.post("/config", summary="批量保存站点配置", dependencies=[DependPermission])
async def save_site_configs(
    site_in: SiteConfigBatchUpdate,
    session: AsyncSession = Depends(get_session),
):
    before_items = await config_controller.get_site_configs(session)
    before_map = {item["config_key"]: item["value"] for item in before_items}
    pairs = [(item.config_key, item.value) for item in site_in.items]
    data = await config_controller.batch_update_site_configs(session, pairs)
    after_map = {item["config_key"]: item["value"] for item in data}
    await record_operate_log(
        session,
        type="site",
        sub_type=OperateType.UPDATE,
        action=f"更新站点配置（{len(pairs)} 项）",
        extra=compute_field_diff(before_map, after_map),
    )
    await session.commit()
    return Success(msg="保存成功", data=data)
