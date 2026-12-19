from datetime import datetime
from typing import Annotated, Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.job import job_controller
from app.core.database import get_session
from app.core.dependency import DependPermission
from app.core.operate_log import compute_field_diff, record_operate_log
from app.core.scheduler import get_available_handlers, next_run_time
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.models.job import ScheduledJob
from app.schemas.base import Success, SuccessExtra
from app.schemas.jobs import JobCreate, JobRunIn, JobToggleStatusIn, JobUpdate
from app.settings.config import settings

router = APIRouter(dependencies=[DependPermission])


def _empty_str_to_none(value: Any) -> Any:
    if value == "":
        return None
    return value


@router.get("/list", summary="查看定时任务列表")
async def list_jobs(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    name: Optional[str] = Query(None, description="任务名称"),
    handler_name: Optional[str] = Query(None, description="处理器名称"),
    status: Optional[int] = Query(None, description="任务状态(0正常 1暂停)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if name:
        where_clauses.append(ScheduledJob.name.contains(name))
    if handler_name:
        where_clauses.append(ScheduledJob.handler_name.contains(handler_name))
    if status is not None:
        where_clauses.append(ScheduledJob.status == status)

    total, items = await job_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[ScheduledJob.id.desc()],
    )
    data = []
    for obj in items:
        row = orm_to_dict(obj)
        row["next_run_time"] = next_run_time(obj.cron_expression).strftime(settings.DATETIME_FORMAT)
        data.append(row)
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/handlers", summary="获取白名单内置任务处理器列表")
async def list_job_handlers():
    return Success(data=get_available_handlers())


@router.post("/create", summary="创建定时任务")
async def create_job(
    job_in: JobCreate,
    session: AsyncSession = Depends(get_session),
):
    job = await job_controller.create_job(session, obj_in=job_in)
    await record_operate_log(
        session,
        type="job",
        sub_type=OperateType.CREATE,
        biz_id=job.id,
        action=f"创建定时任务 {job.name} ({job.handler_name})",
    )
    await session.commit()
    return Success(msg="Created Successfully", data=orm_to_dict(job))


@router.post("/update", summary="更新定时任务")
async def update_job(
    job_in: JobUpdate,
    session: AsyncSession = Depends(get_session),
):
    before_obj = await job_controller.get(session, id=job_in.id)
    before_snapshot = orm_to_dict(before_obj)
    job = await job_controller.update_job(session, obj_in=job_in)
    after_snapshot = orm_to_dict(job)
    await record_operate_log(
        session,
        type="job",
        sub_type=OperateType.UPDATE,
        biz_id=job.id,
        action=f"更新定时任务 {job.name}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    return Success(msg="Update Successfully", data=orm_to_dict(job))


@router.post("/toggle_status", summary="启用或暂停定时任务")
async def toggle_job_status(
    req_in: JobToggleStatusIn,
    session: AsyncSession = Depends(get_session),
):
    job = await job_controller.toggle_status(session, req_in=req_in)
    await session.commit()
    return Success(msg="操作成功", data=orm_to_dict(job))


@router.post("/run", summary="立即触发执行一次定时任务")
async def run_job(
    req_in: JobRunIn,
    session: AsyncSession = Depends(get_session),
):
    job_log = await job_controller.run_job_now(session, job_id=req_in.id)
    await record_operate_log(
        session,
        type="job",
        sub_type=OperateType.OTHER,
        biz_id=req_in.id,
        action=f"手动执行定时任务(id={req_in.id}, handler={job_log.handler_name})",
    )
    await session.commit()
    return Success(msg="任务执行完成", data=orm_to_dict(job_log))


@router.delete("/delete", summary="删除定时任务")
async def delete_job(
    id: int = Query(..., description="任务ID"),
    session: AsyncSession = Depends(get_session),
):
    job = await job_controller.get(session, id=id)
    await job_controller.remove(session, id=id)
    await record_operate_log(
        session,
        type="job",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除定时任务 {job.name}",
    )
    await session.commit()
    return Success(msg="Deleted Success")


@router.get("/logs", summary="查看定时任务执行日志")
async def list_job_logs(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    job_id: Optional[int] = Query(None, description="任务ID"),
    handler_name: Optional[str] = Query(None, description="处理器名称"),
    status: Optional[int] = Query(None, description="执行状态(2执行中 3成功 4失败)"),
    start_time: Annotated[
        Optional[datetime], BeforeValidator(_empty_str_to_none), Query(description="开始时间")
    ] = None,
    end_time: Annotated[Optional[datetime], BeforeValidator(_empty_str_to_none), Query(description="结束时间")] = None,
    session: AsyncSession = Depends(get_session),
):
    total, items = await job_controller.list_logs(
        session,
        page=page,
        page_size=page_size,
        job_id=job_id,
        handler_name=handler_name,
        status=status,
        start_time=start_time,
        end_time=end_time,
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)
