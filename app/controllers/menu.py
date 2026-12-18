from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.crud import CRUDBase
from app.models.admin import Api, Menu
from app.models.base import orm_to_dict
from app.models.enums import MenuType
from app.schemas.menus import MenuCreate, MenuUpdate, validate_perms


class MenuController(CRUDBase[Menu, MenuCreate, MenuUpdate]):
    """菜单与页面控件（按钮/页签）业务逻辑控制器。"""

    def __init__(self):
        super().__init__(model=Menu)

    async def get_by_menu_path(self, session: AsyncSession, path: str) -> Optional[Menu]:
        """按菜单路径查询单条菜单记录。"""
        return await session.scalar(select(self.model).where(self.model.path == path).limit(1))

    async def bind_apis(self, session: AsyncSession, menu: Menu, api_ids: list[int]) -> None:
        """为菜单/按钮绑定后端接口关联（menu_api）。"""
        unique_ids = list(dict.fromkeys(api_ids))
        if unique_ids:
            apis = list((await session.scalars(select(Api).where(Api.id.in_(unique_ids)))).all())
            api_map = {api.id: api for api in apis}
            missing = [aid for aid in unique_ids if aid not in api_map]
            if missing:
                raise HTTPException(status_code=400, detail=f"接口 ID 不存在: {missing}")
            api_objs = [api_map[aid] for aid in unique_ids]
        else:
            api_objs = []

        if "apis" in inspect(menu).unloaded:
            loaded = await session.scalar(select(Menu).options(selectinload(Menu.apis)).where(Menu.id == menu.id))
            if loaded is not None:
                menu = loaded
        menu.apis = api_objs
        await session.flush()

    async def validate_menu_node(
        self,
        session: AsyncSession,
        *,
        menu_type: MenuType | str,
        parent_id: int,
        perms: Optional[str],
        path: str,
        component: str,
        exclude_id: Optional[int] = None,
    ) -> None:
        """对菜单/按钮/页签节点执行层级合法性、降级阻断、权限唯一性与字段完整性校验。"""
        resolved_type = MenuType(menu_type)

        if parent_id < 0:
            raise HTTPException(status_code=400, detail="parent_id 不能为负数")

        if exclude_id is not None and parent_id == exclude_id:
            raise HTTPException(status_code=400, detail="菜单不能将自身设为父节点")

        # 校验父节点存在性与允许挂载的父级类型
        if resolved_type in (MenuType.BUTTON, MenuType.TAB):
            if parent_id == 0:
                raise HTTPException(status_code=400, detail="button/tab 节点必须挂载在 menu 页面下")
            parent = await session.scalar(select(Menu).where(Menu.id == parent_id))
            if parent is None:
                raise HTTPException(status_code=400, detail=f"父节点 (id={parent_id}) 不存在")
            if parent.menu_type != MenuType.MENU.value:
                raise HTTPException(status_code=400, detail="button/tab 仅允许挂载在 menu 类型节点下")
        elif parent_id != 0:
            parent = await session.scalar(select(Menu).where(Menu.id == parent_id))
            if parent is None:
                raise HTTPException(status_code=400, detail=f"父节点 (id={parent_id}) 不存在")
            if parent.menu_type != MenuType.CATALOG.value:
                raise HTTPException(status_code=400, detail="catalog/menu 仅允许挂载在 catalog 类型父节点下")

        # 更新为 button/tab 时，禁止节点下仍存在子节点
        if exclude_id is not None and resolved_type in (MenuType.BUTTON, MenuType.TAB):
            child_count = await session.scalar(
                select(func.count()).select_from(Menu).where(Menu.parent_id == exclude_id)
            )
            if child_count:
                raise HTTPException(status_code=400, detail="当前节点存在子节点，禁止降级为 button/tab")

        # 校验 perms 全局唯一性（排除自身）
        normalized_perms = validate_perms(perms)
        if normalized_perms:
            perms_stmt = select(Menu.id).where(Menu.perms == normalized_perms)
            if exclude_id is not None:
                perms_stmt = perms_stmt.where(Menu.id != exclude_id)
            if await session.scalar(perms_stmt.limit(1)) is not None:
                raise HTTPException(status_code=400, detail=f"权限标识 '{normalized_perms}' 已存在")

        # 字段完整性复核（尤其覆盖更新合并旧字段后的场景）
        path_val = path.strip()
        component_val = component.strip()
        if resolved_type in (MenuType.BUTTON, MenuType.TAB):
            if not normalized_perms:
                raise HTTPException(status_code=400, detail="button/tab 类型必须填写有效的 perms 权限标识")
        elif resolved_type == MenuType.MENU:
            if not path_val:
                raise HTTPException(status_code=400, detail="menu 类型必须填写 path")
            if not component_val:
                raise HTTPException(status_code=400, detail="menu 类型必须填写 component")
        else:
            if not path_val:
                raise HTTPException(status_code=400, detail="catalog 类型必须填写 path")

    async def get_menu_tree(self, session: AsyncSession, *, include_controls: bool = False) -> list[dict[str, Any]]:
        """单次查询全表并在内存中构建菜单树，同时为每个页面节点统计 button_count 与 tab_count。"""
        menus = list((await session.scalars(select(Menu).order_by(Menu.sort, Menu.id))).all())
        nodes_by_id: dict[int, dict[str, Any]] = {}
        for menu in menus:
            node = orm_to_dict(menu)
            node["children"] = []
            node["button_count"] = 0
            node["tab_count"] = 0
            nodes_by_id[menu.id] = node

        roots: list[dict[str, Any]] = []
        control_types = (MenuType.BUTTON.value, MenuType.TAB.value)

        for menu in menus:
            node = nodes_by_id[menu.id]
            is_control = menu.menu_type in control_types
            if menu.parent_id == 0:
                if include_controls or not is_control:
                    roots.append(node)
                continue

            parent_node = nodes_by_id.get(menu.parent_id)
            if parent_node is None:
                continue

            if menu.menu_type == MenuType.BUTTON.value:
                parent_node["button_count"] += 1
            elif menu.menu_type == MenuType.TAB.value:
                parent_node["tab_count"] += 1

            if include_controls or not is_control:
                parent_node["children"].append(node)

        return roots

    async def get_page_controls(self, session: AsyncSession, menu_id: int) -> dict[str, Any]:
        """获取指定页面菜单下的按钮与页签控件列表，按 (sort, id) 升序排列。"""
        page = await session.scalar(select(Menu).where(Menu.id == menu_id))
        if page is None or page.menu_type != MenuType.MENU.value:
            raise HTTPException(status_code=400, detail="指定的菜单不存在或不是页面(menu)类型")

        stmt = (
            select(Menu)
            .where(
                Menu.parent_id == menu_id,
                Menu.menu_type.in_([MenuType.BUTTON.value, MenuType.TAB.value]),
            )
            .order_by(Menu.sort, Menu.id)
        )
        controls = list((await session.scalars(stmt)).all())
        buttons = [orm_to_dict(ctrl) for ctrl in controls if ctrl.menu_type == MenuType.BUTTON.value]
        tabs = [orm_to_dict(ctrl) for ctrl in controls if ctrl.menu_type == MenuType.TAB.value]
        return {
            "page": orm_to_dict(page),
            "buttons": buttons,
            "tabs": tabs,
        }

    async def remove_menu(self, session: AsyncSession, id: int) -> None:
        """校验非内置且无子节点后删除菜单/控件记录并提交事务。"""
        menu_obj = await self.get(session, id=id)
        if menu_obj.is_builtin:
            raise HTTPException(status_code=400, detail="内置菜单不允许删除")
        child_stmt = select(func.count()).select_from(self.model).where(self.model.parent_id == id)
        child_count = await session.scalar(child_stmt)
        if child_count:
            raise HTTPException(status_code=400, detail="Cannot delete a menu with child menus")
        await self.remove(session, id=id)
        await session.commit()


menu_controller = MenuController()
