from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.base import Base

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class CRUDBase(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    """基于 SQLAlchemy 2.0 AsyncSession 的通用异步 CRUD 基类。"""

    def __init__(self, model: type[ModelType]):
        self.model = model

    async def get(
        self,
        session: AsyncSession,
        id: int,
        *,
        options: Sequence[Any] = (),
    ) -> ModelType:
        """按主键 ID 查询单条记录，不存在时直接抛出 NotFoundError。"""
        stmt = select(self.model).where(self.model.id == id)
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
    ) -> tuple[int, list[ModelType]]:
        """分页查询记录列表及总数，支持过滤条件、排序与关系预加载选项。"""
        count_stmt = select(func.count()).select_from(self.model)
        if where_clauses:
            count_stmt = count_stmt.where(*where_clauses)
        total = (await session.scalar(count_stmt)) or 0

        stmt = select(self.model)
        if where_clauses:
            stmt = stmt.where(*where_clauses)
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
        """创建记录并执行 flush + refresh（事务提交由上层控制）。"""
        obj_dict = obj_in if isinstance(obj_in, dict) else obj_in.model_dump()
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
        """按主键 ID 更新记录并执行 flush + refresh。"""
        obj = await self.get(session, id)
        if isinstance(obj_in, dict):
            obj_dict = {k: v for k, v in obj_in.items() if k != "id"}
        else:
            obj_dict = obj_in.model_dump(exclude_unset=True, exclude={"id"})
        for key, value in obj_dict.items():
            setattr(obj, key, value)
        await session.flush()
        await session.refresh(obj)
        return obj

    async def remove(self, session: AsyncSession, id: int) -> None:
        """按主键 ID 删除记录并立即 flush。"""
        obj = await self.get(session, id)
        await session.delete(obj)
        await session.flush()
