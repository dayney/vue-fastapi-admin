from datetime import datetime
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.log import build_csv_response, login_log_controller, resolve_delete_ids
from app.core.database import get_session
from app.core.operate_log import record_operate_log
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.models.log import LoginLog
from app.schemas.base import Success, SuccessExtra
from app.schemas.logs import empty_str_to_none

router = APIRouter()


@router.get("/list", summary="查看登录日志列表")
async def list_login_logs(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    username: str = Query("", description="用户账号"),
    result: Optional[int] = Query(None, description="登录结果"),
    log_type: Optional[int] = Query(None, description="日志类型"),
    user_ip: str = Query("", description="用户IP"),
    start_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="开始时间")] = None,
    end_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    """分页查询登录日志列表。"""
    where_clauses = login_log_controller.build_filters(
        username=username,
        result=result,
        log_type=log_type,
        user_ip=user_ip,
        start_time=start_time,
        end_time=end_time,
    )
    total, items = await login_log_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[LoginLog.created_at.desc(), LoginLog.id.desc()],
    )
    data = [orm_to_dict(item) for item in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/export", summary="导出登录日志")
async def export_login_logs(
    username: str = Query("", description="用户账号"),
    result: Optional[int] = Query(None, description="登录结果"),
    log_type: Optional[int] = Query(None, description="日志类型"),
    user_ip: str = Query("", description="用户IP"),
    start_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="开始时间")] = None,
    end_time: Annotated[Optional[datetime], BeforeValidator(empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    """按筛选条件导出 UTF-8 BOM CSV 格式的登录日志，并记录导出操作日志。"""
    where_clauses = login_log_controller.build_filters(
        username=username,
        result=result,
        log_type=log_type,
        user_ip=user_ip,
        start_time=start_time,
        end_time=end_time,
    )
    items = await login_log_controller.list_all_for_export(session, where_clauses)
    await record_operate_log(
        session,
        type="loginlog",
        sub_type=OperateType.EXPORT,
        action=f"导出登录日志 {len(items)} 条",
        extra={"count": len(items)},
    )
    await session.commit()

    headers = [
        "ID",
        "日志类型",
        "用户ID",
        "用户名",
        "登录结果",
        "失败原因",
        "IP地址",
        "User-Agent",
        "TraceID",
        "创建时间",
    ]
    rows = [
        [
            item.id,
            item.log_type,
            item.user_id,
            item.username,
            item.result,
            item.fail_reason,
            item.user_ip,
            item.user_agent,
            item.trace_id,
            item.created_at,
        ]
        for item in items
    ]
    return build_csv_response(headers, rows, "login_logs.csv")


@router.delete("/delete", summary="删除登录日志")
async def delete_login_logs(
    id: Optional[int] = Query(None, description="单条日志ID"),
    ids: Optional[list[int]] = Query(None, description="批量日志ID列表"),
    session: AsyncSession = Depends(get_session),
):
    """按 ID 或批量 ID 删除登录日志。"""
    target_ids = resolve_delete_ids(id, ids)
    deleted_count = await login_log_controller.delete_by_ids(session, target_ids)
    await session.commit()
    return Success(msg="删除成功", data={"deleted_count": deleted_count})
