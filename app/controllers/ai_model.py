from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.core.ctx import CTX_USER_ID
from app.models.agent import AIModelConfig
from app.models.base import orm_to_dict
from app.models.enums import CommonStatus
from app.schemas.agent import AIModelCreate, AIModelUpdate
from app.services.agent.crypto import encrypt_api_key, mask_api_key


class AIModelController(CRUDBase[AIModelConfig, AIModelCreate, AIModelUpdate]):
    """AI 模型配置控制器（基于 SQLAlchemy 2.0 AsyncSession，不在 Controller 内 commit）。"""

    def __init__(self) -> None:
        super().__init__(model=AIModelConfig)

    async def get_by_code(
        self,
        session: AsyncSession,
        code: str,
        *,
        exclude_id: int | None = None,
    ) -> AIModelConfig | None:
        """按唯一编码查询未删除的模型配置。"""
        stmt = select(AIModelConfig).where(AIModelConfig.code == code, AIModelConfig.deleted_at.is_(None))
        if exclude_id is not None:
            stmt = stmt.where(AIModelConfig.id != exclude_id)
        return await session.scalar(stmt.limit(1))

    async def _clear_other_defaults(self, session: AsyncSession, *, exclude_id: int | None = None) -> None:
        """在设置新默认模型前先释放其他活跃默认模型，满足部分唯一索引约束。"""
        stmt = (
            update(AIModelConfig)
            .where(AIModelConfig.is_default.is_(True), AIModelConfig.deleted_at.is_(None))
            .values(is_default=False)
        )
        if exclude_id is not None:
            stmt = stmt.where(AIModelConfig.id != exclude_id)
        await session.execute(stmt)
        await session.flush()

    async def create_model(self, session: AsyncSession, obj_in: AIModelCreate) -> AIModelConfig:
        """创建模型配置并加密存储非空 API Key。"""
        if obj_in.is_default:
            await self._clear_other_defaults(session)

        payload = obj_in.model_dump(exclude={"api_key"})
        payload["provider_type"] = obj_in.provider_type.value
        payload["status"] = int(obj_in.status)

        raw_key = (obj_in.api_key or "").strip()
        if raw_key:
            payload["api_key_encrypted"] = encrypt_api_key(raw_key)
            payload["api_key_masked"] = mask_api_key(raw_key)
        else:
            payload["api_key_encrypted"] = None
            payload["api_key_masked"] = ""

        return await self.create(session, payload)

    async def update_model(self, session: AsyncSession, obj_in: AIModelUpdate) -> AIModelConfig:
        """更新模型配置；api_key 为空时保留原密文。"""
        existing = await self.get(session, id=obj_in.id)
        if obj_in.is_default and not existing.is_default:
            await self._clear_other_defaults(session, exclude_id=obj_in.id)

        payload = obj_in.model_dump(exclude={"id", "api_key"})
        payload["provider_type"] = obj_in.provider_type.value
        payload["status"] = int(obj_in.status)

        raw_key = (obj_in.api_key or "").strip()
        if raw_key:
            payload["api_key_encrypted"] = encrypt_api_key(raw_key)
            payload["api_key_masked"] = mask_api_key(raw_key)

        return await self.update(session, id=obj_in.id, obj_in=payload)

    async def soft_delete_model(self, session: AsyncSession, id: int) -> AIModelConfig:
        """软删除模型配置，并同步重置 is_default 避免占用默认索引。"""
        obj = await self.get(session, id=id)
        obj.is_default = False
        obj.status = CommonStatus.DISABLED.value
        obj.deleted_at = datetime.now(timezone.utc)
        current_user_id = CTX_USER_ID.get() or None
        if current_user_id is not None:
            obj.updated_by = current_user_id
        await session.flush()
        await session.refresh(obj)
        return obj

    @staticmethod
    def serialize_model(obj: AIModelConfig) -> dict[str, Any]:
        """安全序列化模型配置（绝不回传 api_key_encrypted 密文）。"""
        data = orm_to_dict(obj, exclude_fields=["api_key_encrypted"])
        data["has_api_key"] = bool(obj.api_key_encrypted)
        for dec_field in ("temperature", "input_price_per_million", "output_price_per_million"):
            val = data.get(dec_field)
            if isinstance(val, Decimal):
                data[dec_field] = float(val)
        return data


ai_model_controller = AIModelController()
