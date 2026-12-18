import json
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import local_cache
from app.core.crud import CRUDBase
from app.core.ctx import CTX_USER_ID
from app.core.exceptions import NotFoundError
from app.models.base import orm_to_dict
from app.models.config import SysConfig
from app.models.enums import ConfigValueType
from app.schemas.configs import ConfigCreate, ConfigUpdate, validate_and_parse_config_value

CONFIG_CACHE_NAMESPACE = "config"
SITE_CACHE_NAMESPACE = "site"
_CACHE_MISS = object()
MASKED_VALUE = "******"


class ConfigController(CRUDBase[SysConfig, ConfigCreate, ConfigUpdate]):
    """系统参数与站点配置控制器。"""

    def __init__(self) -> None:
        super().__init__(model=SysConfig)

    @staticmethod
    def invalidate_cache() -> None:
        """失效系统参数与站点配置缓存。"""
        local_cache.invalidate(CONFIG_CACHE_NAMESPACE)
        local_cache.invalidate(SITE_CACHE_NAMESPACE)

    async def get_by_key(self, session: AsyncSession, config_key: str) -> Optional[SysConfig]:
        """按参数键名查询单条参数记录。"""
        return await session.scalar(select(SysConfig).where(SysConfig.config_key == config_key))

    async def create_config(self, session: AsyncSession, obj_in: ConfigCreate) -> SysConfig:
        """创建系统参数并校验键名唯一性与值格式，随后失效缓存。"""
        if await self.get_by_key(session, obj_in.config_key) is not None:
            raise HTTPException(status_code=400, detail=f"参数键名 '{obj_in.config_key}' 已存在")

        data = obj_in.model_dump()
        data["value_type"] = obj_in.value_type.value
        data["is_builtin"] = False
        created = await self.create(session, data)
        self.invalidate_cache()
        return created

    async def update_config(self, session: AsyncSession, obj_in: ConfigUpdate) -> SysConfig:
        """更新系统参数：保护内置参数键名、校验唯一性与值类型格式，随后失效缓存。"""
        obj = await self.get(session, id=obj_in.id)

        if obj.is_builtin and obj_in.config_key is not None and obj_in.config_key != obj.config_key:
            raise HTTPException(status_code=400, detail="内置参数不允许修改 config_key")

        if obj_in.config_key is not None and obj_in.config_key != obj.config_key:
            existing = await self.get_by_key(session, obj_in.config_key)
            if existing is not None and existing.id != obj.id:
                raise HTTPException(status_code=400, detail=f"参数键名 '{obj_in.config_key}' 已存在")

        target_value = obj_in.value if obj_in.value is not None else obj.value
        target_value_type = obj_in.value_type.value if obj_in.value_type is not None else obj.value_type
        try:
            validate_and_parse_config_value(target_value, target_value_type)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        update_data = obj_in.model_dump(exclude_unset=True, exclude={"id"})
        if obj_in.value_type is not None:
            update_data["value_type"] = obj_in.value_type.value

        updated = await super().update(session, id=obj_in.id, obj_in=update_data)
        self.invalidate_cache()
        return updated

    async def delete_config(self, session: AsyncSession, id: int) -> None:
        """删除系统参数，内置参数禁止删除，随后失效缓存。"""
        obj = await self.get(session, id=id)
        if obj.is_builtin:
            raise HTTPException(status_code=400, detail="内置参数不允许删除")
        await self.remove(session, id=id, hard=True)
        self.invalidate_cache()

    async def get_public_site_config(self, session: AsyncSession) -> dict[str, Any]:
        """获取免鉴权公开站点配置字典（含 security.captcha_enabled 布尔开关），并走缓存。"""
        cached = local_cache.get(SITE_CACHE_NAMESPACE, "public", default=_CACHE_MISS)
        if cached is not _CACHE_MISS:
            return cached

        stmt = (
            select(SysConfig)
            .where(
                SysConfig.is_public.is_(True),
                or_(SysConfig.category == "site", SysConfig.config_key == "security.captcha_enabled"),
            )
            .order_by(SysConfig.id)
        )
        rows = list((await session.scalars(stmt)).all())
        result: dict[str, Any] = {}
        for row in rows:
            result[row.config_key] = validate_and_parse_config_value(row.value, row.value_type)

        local_cache.set(SITE_CACHE_NAMESPACE, "public", result)
        return result

    async def get_site_configs(self, session: AsyncSession) -> list[dict[str, Any]]:
        """获取全部 category='site' 配置明细。"""
        stmt = select(SysConfig).where(SysConfig.category == "site").order_by(SysConfig.id)
        rows = list((await session.scalars(stmt)).all())
        return [orm_to_dict(row) for row in rows]

    async def batch_update_site_configs(
        self, session: AsyncSession, items: list[tuple[str, Any]]
    ) -> list[dict[str, Any]]:
        """批量保存 category='site' 配置，严格校验键名归属与值类型并刷新缓存。"""
        keys = list(dict.fromkeys(key for key, _ in items))
        rows = list((await session.scalars(select(SysConfig).where(SysConfig.config_key.in_(keys)))).all())
        row_map = {row.config_key: row for row in rows}
        current_user_id = CTX_USER_ID.get() or None

        for key, raw_value in items:
            row = row_map.get(key)
            if row is None or row.category != "site":
                raise HTTPException(status_code=400, detail=f"非法站点配置键: '{key}'")

            vt = ConfigValueType(row.value_type)
            if raw_value is None:
                raise HTTPException(status_code=400, detail=f"站点配置 '{key}' 的值不能为空")
            if vt == ConfigValueType.BOOLEAN and isinstance(raw_value, bool):
                str_value = "true" if raw_value else "false"
            elif vt == ConfigValueType.JSON and isinstance(raw_value, (dict, list)):
                str_value = json.dumps(raw_value, ensure_ascii=False)
            else:
                str_value = str(raw_value)

            try:
                validate_and_parse_config_value(str_value, vt)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"站点配置 '{key}' 值非法: {exc}") from exc

            row.value = str_value
            if current_user_id is not None:
                row.updated_by = current_user_id

        await session.flush()
        self.invalidate_cache()
        return await self.get_site_configs(session)


config_controller = ConfigController()


async def get_config_value(session: AsyncSession, config_key: str) -> Any:
    """读取系统参数并按 value_type 转换为 Python 类型（走 local_cache，缺失直接抛出 NotFoundError）。"""
    cache_key = f"key:{config_key}"
    cached = local_cache.get(CONFIG_CACHE_NAMESPACE, cache_key, default=_CACHE_MISS)
    if cached is not _CACHE_MISS:
        return cached

    obj = await session.scalar(select(SysConfig).where(SysConfig.config_key == config_key))
    if obj is None:
        raise NotFoundError(f"系统参数 '{config_key}' 不存在")

    parsed = validate_and_parse_config_value(obj.value, obj.value_type)
    local_cache.set(CONFIG_CACHE_NAMESPACE, cache_key, parsed)
    return parsed
