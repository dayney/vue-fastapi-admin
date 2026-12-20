import csv
import io
import json
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.core.exceptions import NotFoundError
from app.core.operate_log import record_operate_log
from app.models.enums import ErrorProcessStatus, OperateType
from app.models.log import ErrorLog, LoginLog, OperateLog
from app.settings.config import settings


def normalize_utc_datetime(dt: datetime) -> datetime:
    """确保时间过滤参数携带 UTC 时区信息，避免 asyncpg 比较 TIMESTAMPTZ 时报错。"""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_csv_cell(value: Any) -> str:
    """将任意字段格式化为可写入 CSV 的文本。"""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime(settings.DATETIME_FORMAT)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def build_csv_response(headers: Sequence[str], rows: Sequence[Sequence[Any]], filename: str) -> Response:
    """生成带 UTF-8 BOM 的 CSV 下载响应，确保 Excel 打开中文无乱码。"""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([format_csv_cell(cell) for cell in row])
    content = buffer.getvalue().encode("utf-8")
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def resolve_delete_ids(id: int | None, ids: Sequence[int] | None) -> list[int]:
    """统一解析单个 id 与批量 ids 参数，去重并在为空时 Fail-Fast 抛错。"""
    merged: list[int] = []
    if id is not None:
        merged.append(id)
    if ids:
        merged.extend(ids)
    unique_ids = list(dict.fromkeys(merged))
    if not unique_ids:
        raise HTTPException(status_code=400, detail="请至少提供一条待删除记录 ID")
    return unique_ids


class LoginLogController(CRUDBase[LoginLog, BaseModel, BaseModel]):
    """登录日志控制器。"""

    def __init__(self) -> None:
        super().__init__(model=LoginLog)

    @staticmethod
    def build_filters(
        *,
        username: str = "",
        result: int | None = None,
        log_type: int | None = None,
        user_ip: str = "",
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> list[Any]:
        clauses: list[Any] = []
        if username:
            clauses.append(LoginLog.username.icontains(username))
        if result is not None:
            clauses.append(LoginLog.result == result)
        if log_type is not None:
            clauses.append(LoginLog.log_type == log_type)
        if user_ip:
            clauses.append(LoginLog.user_ip.icontains(user_ip))
        if start_time is not None:
            clauses.append(LoginLog.created_at >= normalize_utc_datetime(start_time))
        if end_time is not None:
            clauses.append(LoginLog.created_at <= normalize_utc_datetime(end_time))
        return clauses

    async def list_all_for_export(self, session: AsyncSession, where_clauses: Sequence[Any]) -> list[LoginLog]:
        stmt = select(LoginLog)
        if where_clauses:
            stmt = stmt.where(*where_clauses)
        stmt = stmt.order_by(LoginLog.created_at.desc(), LoginLog.id.desc())
        return list((await session.scalars(stmt)).all())

    async def delete_by_ids(self, session: AsyncSession, ids: Sequence[int]) -> int:
        res = await session.execute(delete(LoginLog).where(LoginLog.id.in_(ids)))
        deleted_count = int(res.rowcount or 0)
        if deleted_count == 0:
            raise NotFoundError(f"未找到可删除的登录日志: {list(ids)}")
        await record_operate_log(
            session,
            type="loginlog",
            sub_type=OperateType.DELETE,
            biz_id=",".join(str(i) for i in ids),
            action=f"删除登录日志 {deleted_count} 条",
            extra={"ids": list(ids), "deleted_count": deleted_count},
        )
        return deleted_count


class OperateLogController(CRUDBase[OperateLog, BaseModel, BaseModel]):
    """业务操作日志控制器。"""

    def __init__(self) -> None:
        super().__init__(model=OperateLog)

    @staticmethod
    def build_filters(
        *,
        username: str = "",
        type: str = "",
        sub_type: int | None = None,
        success: bool | None = None,
        trace_id: str = "",
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> list[Any]:
        clauses: list[Any] = []
        if username:
            clauses.append(OperateLog.username.icontains(username))
        if type:
            clauses.append(OperateLog.type == type)
        if sub_type is not None:
            clauses.append(OperateLog.sub_type == sub_type)
        if success is not None:
            clauses.append(OperateLog.success.is_(success))
        if trace_id:
            # 支持输入完整 trace_id 或 8 位短参考编号前缀检索
            clauses.append(OperateLog.trace_id.istartswith(trace_id.strip()))
        if start_time is not None:
            clauses.append(OperateLog.created_at >= normalize_utc_datetime(start_time))
        if end_time is not None:
            clauses.append(OperateLog.created_at <= normalize_utc_datetime(end_time))
        return clauses

    async def list_all_for_export(self, session: AsyncSession, where_clauses: Sequence[Any]) -> list[OperateLog]:
        stmt = select(OperateLog)
        if where_clauses:
            stmt = stmt.where(*where_clauses)
        stmt = stmt.order_by(OperateLog.created_at.desc(), OperateLog.id.desc())
        return list((await session.scalars(stmt)).all())

    async def delete_by_ids(self, session: AsyncSession, ids: Sequence[int]) -> int:
        res = await session.execute(delete(OperateLog).where(OperateLog.id.in_(ids)))
        deleted_count = int(res.rowcount or 0)
        if deleted_count == 0:
            raise NotFoundError(f"未找到可删除的操作日志: {list(ids)}")
        return deleted_count


class ErrorLogController(CRUDBase[ErrorLog, BaseModel, BaseModel]):
    """系统异常日志控制器。"""

    def __init__(self) -> None:
        super().__init__(model=ErrorLog)

    @staticmethod
    def build_filters(
        *,
        process_status: int | None = None,
        exception_name: str = "",
        trace_id: str = "",
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> list[Any]:
        clauses: list[Any] = []
        if process_status is not None:
            clauses.append(ErrorLog.process_status == process_status)
        if exception_name:
            clauses.append(ErrorLog.exception_name.icontains(exception_name))
        if trace_id:
            clauses.append(ErrorLog.trace_id == trace_id)
        if start_time is not None:
            clauses.append(ErrorLog.created_at >= normalize_utc_datetime(start_time))
        if end_time is not None:
            clauses.append(ErrorLog.created_at <= normalize_utc_datetime(end_time))
        return clauses

    async def list_all_for_export(self, session: AsyncSession, where_clauses: Sequence[Any]) -> list[ErrorLog]:
        stmt = select(ErrorLog)
        if where_clauses:
            stmt = stmt.where(*where_clauses)
        stmt = stmt.order_by(ErrorLog.created_at.desc(), ErrorLog.id.desc())
        return list((await session.scalars(stmt)).all())

    async def process_error(
        self,
        session: AsyncSession,
        *,
        id: int,
        process_status: ErrorProcessStatus,
        process_user_id: int,
    ) -> ErrorLog:
        """将异常日志标记为已处理或已忽略，并记录处理人与处理时间。"""
        if process_status not in (ErrorProcessStatus.PROCESSED, ErrorProcessStatus.IGNORED):
            raise HTTPException(status_code=400, detail="处理状态只能为已处理(1)或已忽略(2)")

        error_obj = await self.get(session, id=id)
        old_status = error_obj.process_status
        error_obj.process_status = process_status.value
        error_obj.process_user_id = process_user_id
        error_obj.process_time = datetime.now(timezone.utc)
        await session.flush()

        await record_operate_log(
            session,
            type="errorlog",
            sub_type=OperateType.UPDATE,
            biz_id=error_obj.id,
            action=f"处理异常日志 #{error_obj.id} ({error_obj.exception_name})",
            extra={"before_status": old_status, "after_status": process_status.value},
            user_id=process_user_id,
        )
        return error_obj


login_log_controller = LoginLogController()
operate_log_controller = OperateLogController()
error_log_controller = ErrorLogController()
