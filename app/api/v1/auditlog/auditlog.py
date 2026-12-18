from datetime import datetime, timezone
from typing import Annotated, Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.models.admin import AuditLog
from app.models.base import orm_to_dict
from app.schemas.base import SuccessExtra

router = APIRouter()


def _empty_str_to_none(value: Any) -> Any:
    """将查询参数中的空字符串转换为 None，兼容前端未选择时间范围时传空值。"""
    if value == "":
        return None
    return value


def _normalize_utc_datetime(dt: datetime) -> datetime:
    """确保时间参数携带 UTC 时区信息，避免 asyncpg 比较 TIMESTAMPTZ 时报错。"""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.get("/list", summary="查看操作日志")
async def get_audit_log_list(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    username: str = Query("", description="操作人名称"),
    module: str = Query("", description="功能模块"),
    method: str = Query("", description="请求方法"),
    summary: str = Query("", description="接口描述"),
    path: str = Query("", description="请求路径"),
    trace_id: str = Query("", description="链路追踪ID"),
    status: Annotated[Optional[int], BeforeValidator(_empty_str_to_none), Query(description="状态码")] = None,
    start_time: Annotated[Optional[datetime], BeforeValidator(_empty_str_to_none), Query(description="开始时间")] = (
        None
    ),
    end_time: Annotated[Optional[datetime], BeforeValidator(_empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if username:
        where_clauses.append(AuditLog.username.icontains(username))
    if module:
        where_clauses.append(AuditLog.module.icontains(module))
    if method:
        where_clauses.append(AuditLog.method.icontains(method))
    if summary:
        where_clauses.append(AuditLog.summary.icontains(summary))
    if path:
        where_clauses.append(AuditLog.path.icontains(path))
    if trace_id:
        where_clauses.append(AuditLog.trace_id == trace_id)
    if status is not None:
        where_clauses.append(AuditLog.status == status)
    if start_time is not None:
        where_clauses.append(AuditLog.created_at >= _normalize_utc_datetime(start_time))
    if end_time is not None:
        where_clauses.append(AuditLog.created_at <= _normalize_utc_datetime(end_time))

    count_stmt = select(func.count()).select_from(AuditLog)
    stmt = select(AuditLog)
    if where_clauses:
        count_stmt = count_stmt.where(*where_clauses)
        stmt = stmt.where(*where_clauses)

    total = (await session.scalar(count_stmt)) or 0
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)
    audit_log_objs = (await session.scalars(stmt)).all()
    data = [orm_to_dict(audit_log) for audit_log in audit_log_objs]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)
