from datetime import datetime
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.log import build_csv_response, operate_log_controller, resolve_delete_ids
from app.core.database import get_session
from app.core.operate_log import record_operate_log
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.models.log import OperateLog
from app.schemas.base import Success, SuccessExtra
from app.schemas.logs import empty_str_to_none

router = APIRouter()


@router.get("/list", summary="查看业务操作日志列表")
async def list_operate_logs(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    username: str = Query("", description="操作人账号"),
    type: str = Query("", description="操作模块类型"),
    sub_type: Optional[int] = Query(None, description="操作子类型"),
    success: Optional[bool] = Query(None, description="是否成功"),
    trace_id: str = Query("", description="链路追踪ID"),
    start_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="开始时间")] = None,
    end_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    """分页查询业务操作日志列表。"""
    where_clauses = operate_log_controller.build_filters(
        username=username,
        type=type,
        sub_type=sub_type,
        success=success,
        trace_id=trace_id,
        start_time=start_time,
        end_time=end_time,
    )
    total, items = await operate_log_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[OperateLog.created_at.desc(), OperateLog.id.desc()],
    )
    data = [orm_to_dict(item) for item in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看业务操作日志详情")
async def get_operate_log(
    id: int = Query(..., description="操作日志ID"),
    session: AsyncSession = Depends(get_session),
):
    """查看单条业务操作日志详情（包含 extra 字段变更 diff）。"""
    log_obj = await operate_log_controller.get(session, id=id)
    return Success(data=orm_to_dict(log_obj))


@router.get("/export", summary="导出业务操作日志")
async def export_operate_logs(
    username: str = Query("", description="操作人账号"),
    type: str = Query("", description="操作模块类型"),
    sub_type: Optional[int] = Query(None, description="操作子类型"),
    success: Optional[bool] = Query(None, description="是否成功"),
    trace_id: str = Query("", description="链路追踪ID"),
    start_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="开始时间")] = None,
    end_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    """按筛选条件导出 UTF-8 BOM CSV 格式的业务操作日志，并记录导出行为。"""
    where_clauses = operate_log_controller.build_filters(
        username=username,
        type=type,
        sub_type=sub_type,
        success=success,
        trace_id=trace_id,
        start_time=start_time,
        end_time=end_time,
    )
    items = await operate_log_controller.list_all_for_export(session, where_clauses)
    await record_operate_log(
        session,
        type="operatelog",
        sub_type=OperateType.EXPORT,
        action=f"导出操作日志 {len(items)} 条",
        extra={"count": len(items)},
    )
    await session.commit()

    headers = [
        "ID",
        "模块类型",
        "操作子类型",
        "业务对象ID",
        "操作人ID",
        "操作人",
        "操作描述",
        "是否成功",
        "请求方法",
        "请求URL",
        "IP地址",
        "扩展信息",
        "TraceID",
        "创建时间",
    ]
    rows = [
        [
            item.id,
            item.type,
            item.sub_type,
            item.biz_id,
            item.user_id,
            item.username,
            item.action,
            item.success,
            item.request_method,
            item.request_url,
            item.user_ip,
            item.extra,
            item.trace_id,
            item.created_at,
        ]
        for item in items
    ]
    return build_csv_response(headers, rows, "operate_logs.csv")


@router.delete("/delete", summary="删除业务操作日志")
async def delete_operate_logs(
    id: Optional[int] = Query(None, description="单条日志ID"),
    ids: Optional[list[int]] = Query(None, description="批量日志ID列表"),
    session: AsyncSession = Depends(get_session),
):
    """按 ID 或批量 ID 删除业务操作日志。"""
    target_ids = resolve_delete_ids(id, ids)
    deleted_count = await operate_log_controller.delete_by_ids(session, target_ids)
    await session.commit()
    return Success(msg="删除成功", data={"deleted_count": deleted_count})
