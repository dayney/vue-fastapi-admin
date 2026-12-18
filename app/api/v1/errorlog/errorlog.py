from datetime import datetime
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.log import build_csv_response, error_log_controller
from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.core.operate_log import record_operate_log
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.models.log import ErrorLog
from app.schemas.base import Success, SuccessExtra
from app.schemas.logs import ErrorLogProcessIn, empty_str_to_none

router = APIRouter()


@router.get("/list", summary="查看异常日志列表")
async def list_error_logs(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    process_status: Optional[int] = Query(None, description="处理状态(0未处理 1已处理 2已忽略)"),
    exception_name: str = Query("", description="异常类名"),
    trace_id: str = Query("", description="链路追踪ID"),
    start_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="开始时间")] = None,
    end_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    """分页查询系统未捕获异常日志列表。"""
    where_clauses = error_log_controller.build_filters(
        process_status=process_status,
        exception_name=exception_name,
        trace_id=trace_id,
        start_time=start_time,
        end_time=end_time,
    )
    total, items = await error_log_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[ErrorLog.created_at.desc(), ErrorLog.id.desc()],
    )
    data = [orm_to_dict(item) for item in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看异常日志详情")
async def get_error_log(
    id: int = Query(..., description="异常日志ID"),
    session: AsyncSession = Depends(get_session),
):
    """查看单条异常日志完整详情（含完整异常堆栈与请求参数）。"""
    error_obj = await error_log_controller.get(session, id=id)
    return Success(data=orm_to_dict(error_obj))


@router.post("/process", summary="处理异常日志")
async def process_error_log(
    req_in: ErrorLogProcessIn,
    session: AsyncSession = Depends(get_session),
):
    """标记异常日志为已处理或已忽略，记录处理人与处理时间。"""
    operator_id = CTX_USER_ID.get()
    error_obj = await error_log_controller.process_error(
        session,
        id=req_in.id,
        process_status=req_in.process_status,
        process_user_id=operator_id,
    )
    await session.commit()
    return Success(msg="处理成功", data=orm_to_dict(error_obj))


@router.get("/export", summary="导出异常日志")
async def export_error_logs(
    process_status: Optional[int] = Query(None, description="处理状态(0未处理 1已处理 2已忽略)"),
    exception_name: str = Query("", description="异常类名"),
    trace_id: str = Query("", description="链路追踪ID"),
    start_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="开始时间")] = None,
    end_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    """按筛选条件导出 UTF-8 BOM CSV 格式的异常日志，并记录导出操作日志。"""
    where_clauses = error_log_controller.build_filters(
        process_status=process_status,
        exception_name=exception_name,
        trace_id=trace_id,
        start_time=start_time,
        end_time=end_time,
    )
    items = await error_log_controller.list_all_for_export(session, where_clauses)
    await record_operate_log(
        session,
        type="errorlog",
        sub_type=OperateType.EXPORT,
        action=f"导出异常日志 {len(items)} 条",
        extra={"count": len(items)},
    )
    await session.commit()

    headers = [
        "ID",
        "异常类名",
        "异常信息",
        "请求方法",
        "请求URL",
        "处理状态",
        "处理人ID",
        "处理时间",
        "IP地址",
        "TraceID",
        "创建时间",
    ]
    rows = [
        [
            item.id,
            item.exception_name,
            item.exception_message,
            item.request_method,
            item.request_url,
            item.process_status,
            item.process_user_id,
            item.process_time,
            item.user_ip,
            item.trace_id,
            item.created_at,
        ]
        for item in items
    ]
    return build_csv_response(headers, rows, "error_logs.csv")
