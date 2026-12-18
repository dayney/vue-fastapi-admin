from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.crud import CRUDBase
from app.models.admin import Api, Menu, Role
from app.schemas.roles import RoleCreate, RoleUpdate


class RoleController(CRUDBase[Role, RoleCreate, RoleUpdate]):
    """角色与权限分配控制器。"""

    def __init__(self):
        super().__init__(model=Role)

    async def is_exist(self, session: AsyncSession, name: str, exclude_id: Optional[int] = None) -> bool:
        """检查指定角色名称是否已存在（忽略已软删除记录）。"""
        stmt = select(self.model.id).where(self.model.name == name, self.model.deleted_at.is_(None))
        if exclude_id is not None:
            stmt = stmt.where(self.model.id != exclude_id)
        return (await session.scalar(stmt.limit(1))) is not None

    async def is_code_exist(self, session: AsyncSession, code: str, exclude_id: Optional[int] = None) -> bool:
        """检查指定角色编码是否已存在（忽略已软删除记录）。"""
        stmt = select(self.model.id).where(self.model.code == code, self.model.deleted_at.is_(None))
        if exclude_id is not None:
            stmt = stmt.where(self.model.id != exclude_id)
        return (await session.scalar(stmt.limit(1))) is not None

    async def update_roles(
        self,
        session: AsyncSession,
        role: Role,
        menu_ids: list[int],
        api_infos: list[dict],
    ) -> None:
        """原子校验并替换角色的菜单/控件与后端接口权限集合。"""
        loaded_role = await session.scalar(
            select(Role)
            .options(selectinload(Role.menus), selectinload(Role.apis))
            .where(Role.id == role.id, Role.deleted_at.is_(None))
            .execution_options(populate_existing=True)
        )
        if loaded_role is None:
            raise HTTPException(status_code=404, detail=f"Role(id={role.id}) 不存在")

        unique_menu_ids = list(dict.fromkeys(menu_ids))
        all_menus = (await session.scalars(select(Menu))).all()
        menu_map = {menu.id: menu for menu in all_menus}

        missing_menu_ids = [mid for mid in unique_menu_ids if mid not in menu_map]
        if missing_menu_ids:
            raise HTTPException(status_code=400, detail=f"菜单或控件 ID 不存在: {missing_menu_ids}")

        selected_id_set = set(unique_menu_ids)
        selected_menus = [menu_map[mid] for mid in unique_menu_ids]
        for menu_obj in selected_menus:
            if menu_obj.parent_id != 0 and menu_obj.parent_id not in selected_id_set:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"节点 '{menu_obj.name}' (id={menu_obj.id}) 的父级节点 (id={menu_obj.parent_id}) 必须同时选中"
                    ),
                )

        raw_pairs: list[tuple[str, str]] = []
        for item in api_infos:
            method = item.get("method")
            path = item.get("path")
            if not method or not path:
                raise HTTPException(status_code=400, detail="api_infos 每项必须包含有效的 method 与 path")
            raw_pairs.append((str(method), str(path)))
        unique_api_pairs = list(dict.fromkeys(raw_pairs))

        selected_apis: list[Api] = []
        if unique_api_pairs:
            api_rows = (
                await session.scalars(select(Api).where(tuple_(Api.method, Api.path).in_(unique_api_pairs)))
            ).all()
            api_map = {(api.method, api.path): api for api in api_rows}
            missing_apis = [pair for pair in unique_api_pairs if pair not in api_map]
            if missing_apis:
                raise HTTPException(status_code=400, detail=f"接口权限不存在: {missing_apis}")
            selected_apis = [api_map[pair] for pair in unique_api_pairs]

        try:
            loaded_role.menus = selected_menus
            loaded_role.apis = selected_apis
            await session.commit()
        except Exception:
            await session.rollback()
            raise


role_controller = RoleController()
