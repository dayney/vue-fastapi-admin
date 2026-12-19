from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers.menu import menu_controller
from app.core.data_scope import get_user_effective_apis, invalidate_permission_cache
from app.core.database import get_session
from app.core.operate_log import record_operate_log
from app.models.admin import Menu
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.schemas.base import Success

router = APIRouter()

__all__ = [
    "router",
    "MenuBindApisIn",
    "get_user_effective_apis",
    "invalidate_permission_cache",
]


class MenuBindApisIn(BaseModel):
    """菜单/控件绑定后端 API 入参模型。"""

    menu_id: int = Field(..., description="菜单或控件ID")
    api_ids: list[int] = Field(default_factory=list, description="绑定的后端API ID列表")


@router.get("/apis", summary="查询菜单/控件绑定的API")
async def get_menu_apis(
    menu_id: int = Query(..., description="菜单或控件ID"),
    session: AsyncSession = Depends(get_session),
):
    menu_obj = await menu_controller.get(session, id=menu_id, options=(selectinload(Menu.apis),))
    sorted_apis = sorted(menu_obj.apis, key=lambda api: api.id)
    return Success(
        data={
            "menu_id": menu_obj.id,
            "api_ids": [api.id for api in sorted_apis],
            "apis": [orm_to_dict(api) for api in sorted_apis],
        }
    )


@router.post("/bind_apis", summary="绑定菜单/控件关联API")
async def bind_menu_apis(
    body: MenuBindApisIn,
    session: AsyncSession = Depends(get_session),
):
    menu_obj = await menu_controller.get(session, id=body.menu_id, options=(selectinload(Menu.apis),))
    await menu_controller.bind_apis(session, menu_obj, body.api_ids)
    await record_operate_log(
        session,
        type="menu",
        sub_type=OperateType.GRANT,
        biz_id=menu_obj.id,
        action=f"绑定菜单/控件 {menu_obj.name} 关联 API（{len(body.api_ids)} 个）",
        extra={"api_ids": body.api_ids},
    )
    await session.commit()
    invalidate_permission_cache()
    bound_ids = [api.id for api in menu_obj.apis]
    return Success(msg="Updated Successfully", data={"menu_id": menu_obj.id, "api_ids": bound_ids})
