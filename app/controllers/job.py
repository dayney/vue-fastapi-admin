from datetime import datetime, timezone
from typing import Optional

from fastapi.exceptions import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.core.scheduler import JOB_HANDLERS, scheduler, validate_cron
from app.models.enums import JobStatus
from app.models.job import JobLog, ScheduledJob
from app.schemas.jobs import JobCreate, JobToggleStatusIn, JobUpdate


def _validate_job_config_status(status: JobStatus) -> int:
    """校验定时任务配置状态只允许 NORMAL(0) 或 PAUSED(1)。"""
    if status not in (JobStatus.NORMAL, JobStatus.PAUSED):
        raise HTTPException(status_code=400, detail="定时任务状态仅支持 0(正常) 或 1(暂停)")
    return status.value


def _validate_handler_and_cron(handler_name: str, cron_expression: str) -> None:
    """校验处理器处于白名单且 Cron 表达式语法合法。"""
    if handler_name not in JOB_HANDLERS:
        allowed = ", ".join(JOB_HANDLERS.keys())
        raise HTTPException(status_code=400, detail=f"非法的任务处理器 '{handler_name}'，仅允许白名单: {allowed}")
    try:
        validate_cron(cron_expression)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class JobController(CRUDBase[ScheduledJob, JobCreate, JobUpdate]):
    """定时任务管理控制器。"""

    def __init__(self) -> None:
        super().__init__(model=ScheduledJob)

    async def create_job(self, session: AsyncSession, obj_in: JobCreate) -> ScheduledJob:
        """创建定时任务并校验名称唯一性、处理器白名单及 Cron 合法性。"""
        dup_id = await session.scalar(select(ScheduledJob.id).where(ScheduledJob.name == obj_in.name).limit(1))
        if dup_id is not None:
            raise HTTPException(status_code=400, detail=f"任务名称 '{obj_in.name}' 已存在")

        _validate_handler_and_cron(obj_in.handler_name, obj_in.cron_expression)
        data = obj_in.model_dump()
        data["status"] = _validate_job_config_status(obj_in.status)
        return await self.create(session, obj_in=data)

    async def update_job(self, session: AsyncSession, obj_in: JobUpdate) -> ScheduledJob:
        """更新定时任务并校验名称唯一性、处理器白名单及 Cron 合法性。"""
        job = await self.get(session, id=obj_in.id)
        update_data = obj_in.model_dump(exclude_unset=True, exclude={"id"})

        if "name" in update_data and update_data["name"] is not None and update_data["name"] != job.name:
            dup_id = await session.scalar(
                select(ScheduledJob.id)
                .where(ScheduledJob.name == update_data["name"], ScheduledJob.id != job.id)
                .limit(1)
            )
            if dup_id is not None:
                raise HTTPException(status_code=400, detail=f"任务名称 '{update_data['name']}' 已存在")

        merged_handler = update_data.get("handler_name") or job.handler_name
        merged_cron = update_data.get("cron_expression") or job.cron_expression
        _validate_handler_and_cron(merged_handler, merged_cron)

        if "status" in update_data and obj_in.status is not None:
            update_data["status"] = _validate_job_config_status(obj_in.status)

        return await self.update(session, id=obj_in.id, obj_in=update_data)

    async def toggle_status(self, session: AsyncSession, req_in: JobToggleStatusIn) -> ScheduledJob:
        """启用或暂停指定定时任务。"""
        job = await self.get(session, id=req_in.id)
        if req_in.status is None:
            new_status = JobStatus.PAUSED.value if job.status == JobStatus.NORMAL.value else JobStatus.NORMAL.value
        else:
            new_status = _validate_job_config_status(req_in.status)
        job.status = new_status
        await session.flush()
        await session.refresh(job)
        return job

    async def run_job_now(self, session: AsyncSession, job_id: int) -> JobLog:
        """立即触发执行一次指定定时任务并返回执行日志。"""
        await self.get(session, id=job_id)
        job_log = await scheduler.execute_job(job_id, trigger_type="manual")
        if job_log is None:
            raise HTTPException(status_code=409, detail="该任务正在执行中，请勿重复触发")
        return job_log

    async def list_logs(
        self,
        session: AsyncSession,
        *,
        page: int,
        page_size: int,
        job_id: Optional[int] = None,
        handler_name: Optional[str] = None,
        status: Optional[int] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> tuple[int, list[JobLog]]:
        """分页查询定时任务执行日志。"""
        where_clauses = []
        if job_id is not None:
            where_clauses.append(JobLog.job_id == job_id)
        if handler_name:
            where_clauses.append(JobLog.handler_name.contains(handler_name))
        if status is not None:
            where_clauses.append(JobLog.status == status)
        if start_time is not None:
            normalized_start = (
                start_time.replace(tzinfo=timezone.utc)
                if start_time.tzinfo is None
                else start_time.astimezone(timezone.utc)
            )
            where_clauses.append(JobLog.begin_time >= normalized_start)
        if end_time is not None:
            normalized_end = (
                end_time.replace(tzinfo=timezone.utc) if end_time.tzinfo is None else end_time.astimezone(timezone.utc)
            )
            where_clauses.append(JobLog.begin_time <= normalized_end)

        count_stmt = select(func.count()).select_from(JobLog)
        stmt = select(JobLog)
        if where_clauses:
            count_stmt = count_stmt.where(*where_clauses)
            stmt = stmt.where(*where_clauses)

        total = int((await session.scalar(count_stmt)) or 0)
        stmt = stmt.order_by(JobLog.id.desc()).offset((page - 1) * page_size).limit(page_size)
        items = list((await session.scalars(stmt)).all())
        return total, items


job_controller = JobController()
