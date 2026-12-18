from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, DateTime, func, inspect
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.settings.config import settings


class Base(AsyncAttrs, DeclarativeBase):
    """SQLAlchemy 2.0 异步声明式模型基类。"""


class IDMixin:
    """自增 BigInteger 主键混入类。"""

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)


class TimestampMixin:
    """带时区的创建与更新时间混入类（UTC TIMESTAMPTZ）。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        index=True,
    )


class AuditMixin:
    """操作人审计混入类，自动记录创建人与最后更新人 ID。"""

    created_by: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="创建人ID")
    updated_by: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="更新人ID")


class SoftDeleteMixin:
    """软删除混入类（deleted_at 为 NULL 表示未删除）。"""

    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
        index=True,
        comment="软删除时间",
    )


def orm_to_dict(
    obj: Base,
    *,
    exclude_fields: list[str] | None = None,
    m2m_fields: list[str] | None = None,
) -> dict[str, Any]:
    """将 SQLAlchemy ORM 实例序列化为字典，仅读取已加载关系，绝不触发懒加载。"""
    excluded = set(exclude_fields or ())
    mapper = inspect(type(obj))
    data: dict[str, Any] = {}

    for attr in mapper.column_attrs:
        key = attr.key
        if key in excluded:
            continue
        value = getattr(obj, key)
        if isinstance(value, datetime):
            value = value.strftime(settings.DATETIME_FORMAT)
        data[key] = value

    if m2m_fields:
        state = inspect(obj)
        for field in m2m_fields:
            if field in excluded:
                continue
            if field in state.unloaded:
                raise InvalidRequestError(f"{type(obj).__name__}.{field} 未预加载，禁止在 orm_to_dict 中触发懒加载")
            rel_value = getattr(obj, field)
            if rel_value is None:
                data[field] = None
            elif isinstance(rel_value, (list, set, tuple)):
                data[field] = [orm_to_dict(item, exclude_fields=exclude_fields) for item in rel_value]
            else:
                data[field] = orm_to_dict(rel_value, exclude_fields=exclude_fields)

    return data
