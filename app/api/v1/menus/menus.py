from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.menu import menu_controller
from app.core.data_scope import invalidate_permission_cache
from app.core.database import get_session
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.admin import Menu
from app.models.base import orm_to_dict
from app.models.enums import MenuType, OperateType
from app.schemas.base import Fail, Success, SuccessExtra
from app.schemas.menus import MenuCreate, MenuUpdate

router = APIRouter()


@router.get("/list", summary="查看菜单列表")
async def list_menu(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    include_controls: bool = Query(False, description="是否包含按钮与Tab控件"),
    session: AsyncSession = Depends(get_session),
):
    res_menu = await menu_controller.get_menu_tree(session, include_controls=include_controls)
    return SuccessExtra(data=res_menu, total=len(res_menu), page=page, page_size=page_size)


@router.get("/controls", summary="查看页面控件")
async def get_menu_controls(
    menu_id: int = Query(..., description="页面菜单ID"),
    session: AsyncSession = Depends(get_session),
):
    data = await menu_controller.get_page_controls(session, menu_id=menu_id)
    return Success(data=data)


@router.get("/get", summary="查看菜单")
async def get_menu(
    menu_id: int = Query(..., description="菜单id"),
    session: AsyncSession = Depends(get_session),
):
    result = await menu_controller.get(session, id=menu_id)
    return Success(data=orm_to_dict(result))


@router.post("/create", summary="创建菜单")
async def create_menu(
    menu_in: MenuCreate,
    session: AsyncSession = Depends(get_session),
):
    await menu_controller.validate_menu_node(
        session,
        menu_type=menu_in.menu_type,
        parent_id=menu_in.parent_id,
        perms=menu_in.perms,
        path=menu_in.path,
        component=menu_in.component,
    )
    menu_data = menu_in.model_dump(exclude={"api_ids"})
    menu_obj = await menu_controller.create(session, obj_in=menu_data)
    if menu_in.api_ids:
        await menu_controller.bind_apis(session, menu_obj, menu_in.api_ids)
    await record_operate_log(
        session,
        type="menu",
        sub_type=OperateType.CREATE,
        biz_id=menu_obj.id,
        action=f"创建菜单/控件 {menu_obj.name}",
    )
    await session.commit()
    if menu_in.api_ids:
        invalidate_permission_cache()
    return Success(msg="Created Success")


@router.post("/update", summary="更新菜单")
async def update_menu(
    menu_in: MenuUpdate,
    session: AsyncSession = Depends(get_session),
):
    existing = await menu_controller.get(session, id=menu_in.id)
    update_data: dict[str, Any] = menu_in.model_dump(exclude_unset=True, exclude={"id", "api_ids"})

    if "name" in update_data:
        name_val = update_data["name"]
        if not name_val or not name_val.strip():
            raise HTTPException(status_code=400, detail="菜单名称不能为空")
        update_data["name"] = name_val.strip()

    if "menu_type" in update_data and update_data["menu_type"] is None:
        raise HTTPException(status_code=400, detail="menu_type 不能为空")

    if "parent_id" in update_data and update_data["parent_id"] is None:
        raise HTTPException(status_code=400, detail="parent_id 不能为空")

    if "status" in update_data and update_data["status"] is None:
        raise HTTPException(status_code=400, detail="status 不能为空")

    merged_type = MenuType(update_data["menu_type"] if "menu_type" in update_data else existing.menu_type)
    merged_parent_id = update_data["parent_id"] if "parent_id" in update_data else existing.parent_id
    merged_perms = update_data["perms"] if "perms" in update_data else existing.perms
    merged_path = ((update_data["path"] if "path" in update_data else existing.path) or "").strip()
    merged_component = ((update_data["component"] if "component" in update_data else existing.component) or "").strip()

    if merged_type in (MenuType.BUTTON, MenuType.TAB):
        update_data["path"] = ""
        update_data["component"] = ""
        update_data["is_hidden"] = False
        update_data["keepalive"] = False
        update_data["redirect"] = None
        merged_path = ""
        merged_component = ""
    else:
        if "path" in update_data:
            update_data["path"] = merged_path
        if "component" in update_data:
            update_data["component"] = merged_component

    await menu_controller.validate_menu_node(
        session,
        menu_type=merged_type,
        parent_id=merged_parent_id,
        perms=merged_perms,
        path=merged_path,
        component=merged_component,
        exclude_id=menu_in.id,
    )
    before_snapshot = orm_to_dict(existing)
    menu_obj = await menu_controller.update(session, id=menu_in.id, obj_in=update_data)
    if menu_in.api_ids is not None:
        await menu_controller.bind_apis(session, menu_obj, menu_in.api_ids)
        await session.refresh(menu_obj)
    after_snapshot = orm_to_dict(menu_obj)
    await record_operate_log(
        session,
        type="menu",
        sub_type=OperateType.UPDATE,
        biz_id=menu_obj.id,
        action=f"更新菜单/控件 {menu_obj.name}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Updated Success")


@router.delete("/delete", summary="删除菜单")
async def delete_menu(
    id: int = Query(..., description="菜单id"),
    session: AsyncSession = Depends(get_session),
):
    menu_obj = await menu_controller.get(session, id=id)
    if menu_obj.is_builtin:
        raise HTTPException(status_code=400, detail="内置菜单不允许删除")
    child_menu_count = await session.scalar(select(func.count()).select_from(Menu).where(Menu.parent_id == id))
    if child_menu_count:
        return Fail(msg="Cannot delete a menu with child menus")
    await menu_controller.remove_menu(session, id=id)
    await record_operate_log(
        session,
        type="menu",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除菜单/控件 {menu_obj.name}",
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Deleted Success")
