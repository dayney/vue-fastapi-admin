from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ctx import CTX_USER_ID
from app.core.exceptions import NotFoundError
from app.models.base import AuditMixin, Base, SoftDeleteMixin

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class CRUDBase(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    """基于 SQLAlchemy 2.0 AsyncSession 的通用异步 CRUD 基类（自动支持审计人填充与软删除）。"""

    def __init__(self, model: type[ModelType]):
        self.model = model

    def _is_soft_deletable(self) -> bool:
        return issubclass(self.model, SoftDeleteMixin)

    def _is_auditable(self) -> bool:
        return issubclass(self.model, AuditMixin)

    async def get(
        self,
        session: AsyncSession,
        id: int,
        *,
        options: Sequence[Any] = (),
        include_deleted: bool = False,
    ) -> ModelType:
        """按主键 ID 查询单条记录，不存在或已软删除时直接抛出 NotFoundError。"""
        stmt = select(self.model).where(self.model.id == id)
        if not include_deleted and self._is_soft_deletable():
            stmt = stmt.where(self.model.deleted_at.is_(None))
        if options:
            stmt = stmt.options(*options)
        obj = await session.scalar(stmt)
        if obj is None:
            raise NotFoundError(f"{self.model.__name__}(id={id}) 不存在")
        return obj

    async def list(
        self,
        session: AsyncSession,
        page: int,
        page_size: int,
        *,
        where_clauses: Sequence[Any] = (),
        order_by: Sequence[Any] = (),
        options: Sequence[Any] = (),
        include_deleted: bool = False,
    ) -> tuple[int, list[ModelType]]:
        """分页查询记录列表及总数，默认过滤已软删除记录。"""
        effective_clauses = list(where_clauses)
        if not include_deleted and self._is_soft_deletable():
            effective_clauses.append(self.model.deleted_at.is_(None))

        count_stmt = select(func.count()).select_from(self.model)
        if effective_clauses:
            count_stmt = count_stmt.where(*effective_clauses)
        total = (await session.scalar(count_stmt)) or 0

        stmt = select(self.model)
        if effective_clauses:
            stmt = stmt.where(*effective_clauses)
        if options:
            stmt = stmt.options(*options)
        if order_by:
            stmt = stmt.order_by(*order_by)
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)

        items = [*(await session.scalars(stmt)).all()]
        return total, items

    async def create(
        self,
        session: AsyncSession,
        obj_in: CreateSchemaType | dict[str, Any],
    ) -> ModelType:
        """创建记录并自动填充 AuditMixin 创建/更新人，执行 flush + refresh。"""
        obj_dict = dict(obj_in) if isinstance(obj_in, dict) else obj_in.model_dump()
        if self._is_auditable():
            current_user_id = CTX_USER_ID.get() or None
            if current_user_id is not None:
                obj_dict.setdefault("created_by", current_user_id)
                obj_dict.setdefault("updated_by", current_user_id)
        obj = self.model(**obj_dict)
        session.add(obj)
        await session.flush()
        await session.refresh(obj)
        return obj

    async def update(
        self,
        session: AsyncSession,
        id: int,
        obj_in: UpdateSchemaType | dict[str, Any],
    ) -> ModelType:
        """按主键 ID 更新记录并自动填充 AuditMixin 更新人，执行 flush + refresh。"""
        obj = await self.get(session, id)
        if isinstance(obj_in, dict):
            obj_dict = {k: v for k, v in obj_in.items() if k != "id"}
        else:
            obj_dict = obj_in.model_dump(exclude_unset=True, exclude={"id"})
        for key, value in obj_dict.items():
            setattr(obj, key, value)
        if self._is_auditable():
            current_user_id = CTX_USER_ID.get() or None
            if current_user_id is not None:
                obj.updated_by = current_user_id
        await session.flush()
        await session.refresh(obj)
        return obj

    async def remove(self, session: AsyncSession, id: int, *, hard: bool = False) -> None:
        """按主键 ID 删除记录；若模型支持 SoftDeleteMixin 则默认执行软删除。"""
        obj = await self.get(session, id)
        if not hard and self._is_soft_deletable():
            obj.deleted_at = datetime.now(timezone.utc)
            if self._is_auditable():
                current_user_id = CTX_USER_ID.get() or None
                if current_user_id is not None:
                    obj.updated_by = current_user_id
        else:
            await session.delete(obj)
        await session.flush()
