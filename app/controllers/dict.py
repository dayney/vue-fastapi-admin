from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import local_cache
from app.core.crud import CRUDBase
from app.core.exceptions import NotFoundError
from app.models.base import orm_to_dict
from app.models.dict import DictData, DictType
from app.models.enums import CommonStatus
from app.schemas.dicts import DictDataCreate, DictDataUpdate, DictTypeCreate, DictTypeUpdate

DICT_CACHE_NAMESPACE = "dict"
DICT_ALL_CACHE_KEY = "all_grouped"
_CACHE_MISS = object()


class DictTypeController(CRUDBase[DictType, DictTypeCreate, DictTypeUpdate]):
    """数据字典类型控制器。"""

    def __init__(self) -> None:
        super().__init__(model=DictType)

    @staticmethod
    def invalidate_cache() -> None:
        """失效数据字典缓存。"""
        local_cache.invalidate(DICT_CACHE_NAMESPACE)

    async def get_by_type(
        self,
        session: AsyncSession,
        type_code: str,
        *,
        include_deleted: bool = False,
    ) -> Optional[DictType]:
        """按字典类型编码查询字典类型。"""
        stmt = select(DictType).where(DictType.type == type_code)
        if not include_deleted:
            stmt = stmt.where(DictType.deleted_at.is_(None))
        return await session.scalar(stmt)

    async def create_type(self, session: AsyncSession, obj_in: DictTypeCreate) -> DictType:
        """创建数据字典类型并校验编码唯一性，随后失效缓存。"""
        existing = await self.get_by_type(session, obj_in.type, include_deleted=True)
        if existing is not None:
            if existing.deleted_at is None:
                raise HTTPException(status_code=400, detail=f"字典类型 '{obj_in.type}' 已存在")
            raise HTTPException(status_code=400, detail=f"字典类型 '{obj_in.type}' 已被软删除占用，请使用其他编码")

        data = obj_in.model_dump()
        data["is_builtin"] = False
        created = await self.create(session, data)
        self.invalidate_cache()
        return created

    async def update_type(self, session: AsyncSession, obj_in: DictTypeUpdate) -> DictType:
        """更新数据字典类型：内置禁止改 type，非内置允许改 type 并依赖外键级联到 DictData。"""
        obj = await self.get(session, id=obj_in.id)

        if obj.is_builtin and obj_in.type is not None and obj_in.type != obj.type:
            raise HTTPException(status_code=400, detail="内置字典类型不允许修改编码")

        if obj_in.type is not None and obj_in.type != obj.type:
            existing = await self.get_by_type(session, obj_in.type, include_deleted=True)
            if existing is not None and existing.id != obj.id:
                raise HTTPException(status_code=400, detail=f"字典类型 '{obj_in.type}' 已存在")

        updated = await super().update(session, id=obj_in.id, obj_in=obj_in)
        self.invalidate_cache()
        return updated

    async def delete_type(self, session: AsyncSession, id: int) -> None:
        """软删除字典类型：内置禁止删除，存在未删字典项时禁止删除。"""
        obj = await self.get(session, id=id)
        if obj.is_builtin:
            raise HTTPException(status_code=400, detail="内置字典类型不允许删除")

        active_count = await session.scalar(
            select(func.count())
            .select_from(DictData)
            .where(DictData.dict_type == obj.type, DictData.deleted_at.is_(None))
        )
        if active_count:
            raise HTTPException(status_code=400, detail="该字典类型下存在未删除的字典项，请先删除字典项")

        await self.remove(session, id=id)
        self.invalidate_cache()


class DictDataController(CRUDBase[DictData, DictDataCreate, DictDataUpdate]):
    """数据字典项控制器。"""

    def __init__(self) -> None:
        super().__init__(model=DictData)

    async def _ensure_dict_type_exists(self, session: AsyncSession, dict_type: str) -> None:
        exists = await session.scalar(
            select(DictType.id).where(DictType.type == dict_type, DictType.deleted_at.is_(None)).limit(1)
        )
        if exists is None:
            raise HTTPException(status_code=400, detail=f"字典类型 '{dict_type}' 不存在")

    async def _ensure_value_unique(
        self,
        session: AsyncSession,
        dict_type: str,
        value: str,
        *,
        exclude_id: Optional[int] = None,
    ) -> None:
        stmt = select(DictData.id).where(
            DictData.dict_type == dict_type,
            DictData.value == value,
            DictData.deleted_at.is_(None),
        )
        if exclude_id is not None:
            stmt = stmt.where(DictData.id != exclude_id)
        if await session.scalar(stmt.limit(1)) is not None:
            raise HTTPException(status_code=400, detail=f"字典类型 '{dict_type}' 下已存在键值 '{value}'")

    async def create_data(self, session: AsyncSession, obj_in: DictDataCreate) -> DictData:
        """创建字典项，校验所属类型存在性与键值唯一性并失效缓存。"""
        await self._ensure_dict_type_exists(session, obj_in.dict_type)
        await self._ensure_value_unique(session, obj_in.dict_type, obj_in.value)
        created = await self.create(session, obj_in)
        DictTypeController.invalidate_cache()
        return created

    async def update_data(self, session: AsyncSession, obj_in: DictDataUpdate) -> DictData:
        """更新字典项，校验所属类型与键值唯一性并失效缓存。"""
        obj = await self.get(session, id=obj_in.id)
        target_type = obj_in.dict_type if obj_in.dict_type is not None else obj.dict_type
        target_value = obj_in.value if obj_in.value is not None else obj.value

        if obj_in.dict_type is not None and obj_in.dict_type != obj.dict_type:
            await self._ensure_dict_type_exists(session, target_type)
        await self._ensure_value_unique(session, target_type, target_value, exclude_id=obj.id)

        updated = await super().update(session, id=obj_in.id, obj_in=obj_in)
        DictTypeController.invalidate_cache()
        return updated

    async def delete_data(self, session: AsyncSession, id: int) -> None:
        """软删除字典项并失效缓存。"""
        await self.remove(session, id=id)
        DictTypeController.invalidate_cache()

    async def get_all_enabled_grouped(self, session: AsyncSession) -> dict[str, list[dict[str, Any]]]:
        """返回所有启用字典类型下的启用字典项分组字典，并走 local_cache 缓存。"""
        cached = local_cache.get(DICT_CACHE_NAMESPACE, DICT_ALL_CACHE_KEY, default=_CACHE_MISS)
        if cached is not _CACHE_MISS:
            return cached

        enabled_types = list(
            (
                await session.scalars(
                    select(DictType.type)
                    .where(DictType.deleted_at.is_(None), DictType.status == CommonStatus.NORMAL.value)
                    .order_by(DictType.id)
                )
            ).all()
        )
        grouped: dict[str, list[dict[str, Any]]] = {type_code: [] for type_code in enabled_types}
        if enabled_types:
            rows = list(
                (
                    await session.scalars(
                        select(DictData)
                        .where(
                            DictData.deleted_at.is_(None),
                            DictData.status == CommonStatus.NORMAL.value,
                            DictData.dict_type.in_(enabled_types),
                        )
                        .order_by(DictData.sort, DictData.id)
                    )
                ).all()
            )
            for row in rows:
                grouped[row.dict_type].append(orm_to_dict(row))

        local_cache.set(DICT_CACHE_NAMESPACE, DICT_ALL_CACHE_KEY, grouped)
        return grouped

    async def refresh_cache(self, session: AsyncSession) -> dict[str, list[dict[str, Any]]]:
        """清空并重新加载数据字典缓存。"""
        DictTypeController.invalidate_cache()
        return await self.get_all_enabled_grouped(session)


dict_type_controller = DictTypeController()
dict_data_controller = DictDataController()


async def get_dict_label(session: AsyncSession, dict_type: str, value: Any) -> str:
    """根据字典类型与键值获取显示标签（走 local_cache，缺失直接抛出 NotFoundError）。"""
    grouped = await dict_data_controller.get_all_enabled_grouped(session)
    items = grouped.get(dict_type)
    if items is not None:
        target = str(value)
        for item in items:
            if item["value"] == target:
                return str(item["label"])
    raise NotFoundError(f"字典项不存在: dict_type={dict_type}, value={value}")
