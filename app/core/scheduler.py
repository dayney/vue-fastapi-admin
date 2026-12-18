import asyncio
import calendar
import traceback
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.backup import backup_controller
from app.core import database
from app.log import logger
from app.models.admin import AuditLog, User
from app.models.config import SysConfig
from app.models.enums import BackupStatus, CommonStatus, JobStatus
from app.models.file import FileRecord
from app.models.job import JobLog, ScheduledJob
from app.models.log import ErrorLog, LoginLog, OperateLog
from app.models.security import LoginCaptcha, UserSession
from app.settings.config import settings

SCHEDULER_TICK_SECONDS = 30
SCHEDULER_LOCK_NAMESPACE = 9_100_000_000


@dataclass(frozen=True, slots=True)
class CronSchedule:
    """标准 5 段 Cron 表达式解析结果（UTC 时间语义）。"""

    expression: str
    minutes: frozenset[int]
    hours: frozenset[int]
    days_of_month: frozenset[int]
    months: frozenset[int]
    days_of_week: frozenset[int]
    dom_wildcard: bool
    dow_wildcard: bool

    def matches(self, dt: datetime) -> bool:
        """判断给定时间（按 UTC 分钟粒度）是否命中当前 Cron 规则。"""
        utc_dt = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        if utc_dt.minute not in self.minutes or utc_dt.hour not in self.hours or utc_dt.month not in self.months:
            return False
        # 标准 Cron weekday：周日=0, 周一=1 .. 周六=6
        cron_dow = (utc_dt.weekday() + 1) % 7
        dom_match = utc_dt.day in self.days_of_month
        dow_match = cron_dow in self.days_of_week
        if not self.dom_wildcard and not self.dow_wildcard:
            return dom_match or dow_match
        return dom_match and dow_match


def _parse_cron_field(
    token: str,
    *,
    min_val: int,
    max_val: int,
    normalize_sunday: bool = False,
) -> tuple[frozenset[int], bool]:
    """解析单个 Cron 字段（支持 *, */n, a-b, a-b/n, a,b,c）。"""
    cleaned = token.strip()
    if not cleaned:
        raise ValueError("Cron 字段不能为空")

    is_wildcard = cleaned == "*"
    values: set[int] = set()
    effective_max = 7 if normalize_sunday else max_val

    for part in cleaned.split(","):
        if not part:
            raise ValueError(f"Cron 字段语法非法: {token}")
        if "/" in part:
            pieces = part.split("/")
            if len(pieces) != 2 or not pieces[1].isdigit():
                raise ValueError(f"Cron 步长语法非法: {part}")
            range_part, step_str = pieces
            step = int(step_str)
            if step <= 0:
                raise ValueError(f"Cron 步长必须大于 0: {part}")
        else:
            range_part = part
            step = 1

        if range_part == "*":
            start, end = min_val, max_val
        elif "-" in range_part:
            bounds = range_part.split("-")
            if len(bounds) != 2 or not bounds[0].isdigit() or not bounds[1].isdigit():
                raise ValueError(f"Cron 范围语法非法: {part}")
            start, end = int(bounds[0]), int(bounds[1])
            if start > end:
                raise ValueError(f"Cron 范围起止倒置: {part}")
            if start < min_val or end > effective_max:
                raise ValueError(f"Cron 数值越界 [{min_val}-{effective_max}]: {part}")
        else:
            if not range_part.isdigit():
                raise ValueError(f"Cron 数值非法: {part}")
            val = int(range_part)
            if val < min_val or val > effective_max:
                raise ValueError(f"Cron 数值越界 [{min_val}-{effective_max}]: {part}")
            start, end = val, val

        for num in range(start, end + 1, step):
            if normalize_sunday and num == 7:
                values.add(0)
            else:
                values.add(num)

    if not values:
        raise ValueError(f"Cron 字段未匹配任何有效值: {token}")
    return frozenset(values), is_wildcard


def validate_cron(expression: str) -> CronSchedule:
    """校验标准 5 段 Cron 表达式并返回解析对象，非法时抛出 ValueError。"""
    normalized = " ".join((expression or "").strip().split())
    parts = normalized.split(" ")
    if len(parts) != 5 or not normalized:
        raise ValueError(f"Cron 表达式必须为标准 5 段（分 时 日 月 周），当前: {expression!r}")

    minutes, _ = _parse_cron_field(parts[0], min_val=0, max_val=59)
    hours, _ = _parse_cron_field(parts[1], min_val=0, max_val=23)
    days_of_month, dom_wildcard = _parse_cron_field(parts[2], min_val=1, max_val=31)
    months, _ = _parse_cron_field(parts[3], min_val=1, max_val=12)
    days_of_week, dow_wildcard = _parse_cron_field(parts[4], min_val=0, max_val=6, normalize_sunday=True)

    return CronSchedule(
        expression=normalized,
        minutes=minutes,
        hours=hours,
        days_of_month=days_of_month,
        months=months,
        days_of_week=days_of_week,
        dom_wildcard=dom_wildcard,
        dow_wildcard=dow_wildcard,
    )


def next_run_time(expression: str, after: datetime | None = None) -> datetime:
    """计算指定时间之后（严格大于 after）的下一次 Cron 触发时间（UTC）。"""
    schedule = validate_cron(expression)
    base = after or datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    else:
        base = base.astimezone(timezone.utc)

    candidate = base.replace(second=0, microsecond=0) + timedelta(minutes=1)
    max_year = candidate.year + 8

    sorted_months = sorted(schedule.months)
    sorted_hours = sorted(schedule.hours)
    sorted_minutes = sorted(schedule.minutes)

    while candidate.year <= max_year:
        # 1) 跳转月份
        if candidate.month not in schedule.months:
            next_months = [m for m in sorted_months if m > candidate.month]
            if next_months:
                candidate = candidate.replace(month=next_months[0], day=1, hour=0, minute=0)
            else:
                candidate = candidate.replace(year=candidate.year + 1, month=sorted_months[0], day=1, hour=0, minute=0)
            continue

        # 2) 检查日期（dom / dow）
        cron_dow = (candidate.weekday() + 1) % 7
        dom_match = candidate.day in schedule.days_of_month
        dow_match = cron_dow in schedule.days_of_week
        day_ok = (
            (dom_match or dow_match)
            if (not schedule.dom_wildcard and not schedule.dow_wildcard)
            else (dom_match and dow_match)
        )
        if not day_ok:
            days_in_month = calendar.monthrange(candidate.year, candidate.month)[1]
            if candidate.day < days_in_month:
                candidate = candidate.replace(day=candidate.day + 1, hour=0, minute=0)
            else:
                candidate = (candidate.replace(day=1, hour=0, minute=0) + timedelta(days=days_in_month)).replace(
                    hour=0, minute=0
                )
            continue

        # 3) 跳转小时
        if candidate.hour not in schedule.hours:
            next_hours = [h for h in sorted_hours if h > candidate.hour]
            if next_hours:
                candidate = candidate.replace(hour=next_hours[0], minute=0)
            else:
                candidate = candidate.replace(hour=0, minute=0) + timedelta(days=1)
            continue

        # 4) 跳转分钟
        if candidate.minute not in schedule.minutes:
            next_minutes = [m for m in sorted_minutes if m > candidate.minute]
            if next_minutes:
                candidate = candidate.replace(minute=next_minutes[0])
            else:
                candidate = candidate.replace(minute=0) + timedelta(hours=1)
            continue

        return candidate

    raise ValueError(f"Cron 表达式在未来 8 年内无有效触发时间: {expression}")


# ---------------------------------------------------------------------------
# 白名单内置任务处理器
# ---------------------------------------------------------------------------


async def _handle_db_backup(session: AsyncSession, params: dict[str, Any]) -> dict[str, Any]:
    """内置处理器：执行数据库定时备份。"""
    include_uploads = bool(params.get("include_uploads", False))
    backup = await backup_controller.run_backup(
        session,
        trigger_type="schedule",
        include_uploads=include_uploads,
        created_by=None,
    )
    return {
        "backup_id": backup.id,
        "filename": backup.filename,
        "file_size": backup.file_size,
        "status": backup.status,
        "error_msg": backup.error_msg,
    }


async def _handle_log_cleanup(session: AsyncSession, params: dict[str, Any]) -> dict[str, Any]:
    """内置处理器：按系统参数 infra.log_retention_days 清理过期登录/操作/审计/异常日志。"""
    raw_val = await session.scalar(select(SysConfig.value).where(SysConfig.config_key == "infra.log_retention_days"))
    if raw_val is None or not str(raw_val).strip():
        raise ValueError("缺少系统参数: infra.log_retention_days")
    retention_days = int(str(raw_val).strip())
    if retention_days <= 0:
        raise ValueError(f"系统参数 infra.log_retention_days 必须为正整数，当前值: {raw_val}")

    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    deleted: dict[str, int] = {}
    for table_key, model in (
        ("login_log", LoginLog),
        ("operate_log", OperateLog),
        ("auditlog", AuditLog),
        ("error_log", ErrorLog),
    ):
        res = await session.execute(delete(model).where(model.created_at < cutoff))
        deleted[table_key] = int(res.rowcount or 0)

    await session.flush()
    return {"retention_days": retention_days, "deleted": deleted}


def _is_file_referenced(
    file_obj: FileRecord,
    *,
    avatar_file_ids: set[int],
    site_values: list[str],
) -> bool:
    """判断文件记录是否被用户头像或站点配置引用。"""
    if file_obj.id in avatar_file_ids:
        return True
    download_marker = f"/file/download/{file_obj.id}"
    file_id_str = str(file_obj.id)
    for val in site_values:
        if val == file_id_str:
            return True
        if download_marker in val:
            return True
        if file_obj.url and file_obj.url in val:
            return True
        if file_obj.storage_path and file_obj.storage_path in val:
            return True
    return False


def _unlink_storage_file(storage_path: str) -> None:
    """安全删除存储目录内的物理文件，防止路径穿越。"""
    if not storage_path:
        return
    storage_root = Path(settings.STORAGE_DIR).resolve()
    raw_path = Path(storage_path)
    target = raw_path.resolve() if raw_path.is_absolute() else (storage_root / raw_path).resolve()
    if target == storage_root or storage_root not in target.parents:
        # 兼容存储路径已包含 STORAGE_DIR 前缀的情况
        alt_target = Path(storage_path).resolve()
        if storage_root not in alt_target.parents:
            logger.warning(f"跳过越界文件删除: {storage_path}")
            return
        target = alt_target
    target.unlink(missing_ok=True)


async def _handle_file_orphan_cleanup(session: AsyncSession, params: dict[str, Any]) -> dict[str, Any]:
    """内置处理器：清理 24 小时前上传且未绑定 biz_type 且未被站点配置/用户头像引用的孤儿文件。"""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    candidates = list(
        (
            await session.scalars(
                select(FileRecord).where(
                    FileRecord.created_at < cutoff,
                    or_(FileRecord.biz_type.is_(None), FileRecord.biz_type == ""),
                )
            )
        ).all()
    )
    if not candidates:
        return {"deleted_count": 0, "deleted_ids": []}

    avatar_ids = {
        int(fid)
        for fid in (await session.scalars(select(User.avatar_file_id).where(User.avatar_file_id.is_not(None)))).all()
        if fid is not None
    }
    site_values = [
        str(val).strip()
        for val in (await session.scalars(select(SysConfig.value).where(SysConfig.category == "site"))).all()
        if val is not None and str(val).strip()
    ]

    orphan_files = [
        file_obj
        for file_obj in candidates
        if not _is_file_referenced(file_obj, avatar_file_ids=avatar_ids, site_values=site_values)
    ]
    if not orphan_files:
        return {"deleted_count": 0, "deleted_ids": []}

    orphan_ids = [file_obj.id for file_obj in orphan_files]
    for file_obj in orphan_files:
        _unlink_storage_file(file_obj.storage_path)

    await session.execute(delete(FileRecord).where(FileRecord.id.in_(orphan_ids)))
    await session.flush()
    return {"deleted_count": len(orphan_ids), "deleted_ids": orphan_ids}


async def _handle_account_expire(session: AsyncSession, params: dict[str, Any]) -> dict[str, Any]:
    """内置处理器：将已到有效期且仍为正常状态的非超级管理员账号置为停用。"""
    now = datetime.now(timezone.utc)
    expired_users = list(
        (
            await session.scalars(
                select(User).where(
                    User.deleted_at.is_(None),
                    User.is_superuser.is_(False),
                    User.status == CommonStatus.NORMAL.value,
                    User.expire_at.is_not(None),
                    User.expire_at <= now,
                )
            )
        ).all()
    )
    expired_ids: list[int] = []
    for user in expired_users:
        user.status = CommonStatus.DISABLED.value
        user.token_version = (user.token_version or 1) + 1
        expired_ids.append(user.id)

    if expired_ids:
        await session.flush()
    return {"expired_count": len(expired_ids), "user_ids": expired_ids}


async def _handle_session_cleanup(session: AsyncSession, params: dict[str, Any]) -> dict[str, Any]:
    """内置处理器：清理已过期超过 7 天的 UserSession 与 LoginCaptcha。"""
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    res_sessions = await session.execute(delete(UserSession).where(UserSession.expires_at < cutoff))
    res_captchas = await session.execute(delete(LoginCaptcha).where(LoginCaptcha.expires_at < cutoff))
    await session.flush()
    return {
        "deleted_sessions": int(res_sessions.rowcount or 0),
        "deleted_captchas": int(res_captchas.rowcount or 0),
    }


JobHandlerFn = Callable[[AsyncSession, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(frozen=True, slots=True)
class JobHandlerSpec:
    """内置任务处理器白名单描述。"""

    name: str
    label: str
    description: str
    func: JobHandlerFn


JOB_HANDLERS: dict[str, JobHandlerSpec] = {
    "db_backup": JobHandlerSpec(
        name="db_backup",
        label="数据库自动备份",
        description="异步执行 pg_dump 备份 PostgreSQL 数据库，支持 include_uploads 参数",
        func=_handle_db_backup,
    ),
    "log_cleanup": JobHandlerSpec(
        name="log_cleanup",
        label="过期日志清理",
        description="按 infra.log_retention_days 清理过期登录/操作/审计/异常日志",
        func=_handle_log_cleanup,
    ),
    "file_orphan_cleanup": JobHandlerSpec(
        name="file_orphan_cleanup",
        label="孤儿文件清理",
        description="清理 24 小时前上传且未绑定 biz_type 且未被站点配置/用户头像引用的孤儿文件",
        func=_handle_file_orphan_cleanup,
    ),
    "account_expire": JobHandlerSpec(
        name="account_expire",
        label="过期账号停用",
        description="将 expire_at <= now 的正常非超级管理员账号自动置为停用",
        func=_handle_account_expire,
    ),
    "session_cleanup": JobHandlerSpec(
        name="session_cleanup",
        label="过期会话清理",
        description="清理已过期超过 7 天的 UserSession 与 LoginCaptcha",
        func=_handle_session_cleanup,
    ),
}


def get_available_handlers() -> list[dict[str, str]]:
    """返回可用的白名单任务处理器元数据列表。"""
    return [
        {
            "name": spec.name,
            "label": spec.label,
            "description": spec.description,
        }
        for spec in JOB_HANDLERS.values()
    ]


class AsyncCronScheduler:
    """轻量级纯 Python 异步 Cron 调度器（基于 pg_try_advisory_lock 防多 worker 并发重复执行）。"""

    def __init__(self, tick_seconds: int = SCHEDULER_TICK_SECONDS) -> None:
        self.tick_seconds = tick_seconds
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._last_dispatched_minute: dict[int, datetime] = {}

    async def execute_job(
        self,
        job_id: int,
        *,
        trigger_type: str = "manual",
        tick_minute: datetime | None = None,
    ) -> JobLog | None:
        """
        获取 PostgreSQL 会话级咨询锁 (pg_try_advisory_lock) 并执行指定任务。
        若抢锁失败或同分钟窗口已由其他 worker 执行（仅 schedule），返回 None。
        """
        lock_key = SCHEDULER_LOCK_NAMESPACE + int(job_id)

        async with database.engine.connect() as lock_conn:
            locked = bool(await lock_conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": lock_key}))
            if not locked:
                logger.info(f"任务 job_id={job_id} 未获取到咨询锁，跳过本次调度（其他 worker 执行中）")
                return None

            try:
                async with database.AsyncSessionLocal() as meta_session:
                    job = await meta_session.scalar(select(ScheduledJob).where(ScheduledJob.id == job_id))
                    if job is None:
                        raise ValueError(f"定时任务(id={job_id})不存在")

                    spec = JOB_HANDLERS.get(job.handler_name)
                    if spec is None:
                        raise ValueError(f"未注册的非法任务处理器: {job.handler_name}")

                    if trigger_type == "schedule" and tick_minute is not None:
                        already_ran_id = await meta_session.scalar(
                            select(JobLog.id).where(JobLog.job_id == job.id, JobLog.begin_time >= tick_minute).limit(1)
                        )
                        if already_ran_id is not None:
                            return None

                    begin_time = datetime.now(timezone.utc)
                    job_log = JobLog(
                        job_id=job.id,
                        handler_name=job.handler_name,
                        handler_param=job.handler_param or {},
                        begin_time=begin_time,
                        status=JobStatus.RUNNING.value,
                    )
                    meta_session.add(job_log)
                    await meta_session.commit()
                    await meta_session.refresh(job_log)

                    max_attempts = 1 + max(0, int(job.retry_count or 0))
                    retry_interval = max(0, int(job.retry_interval or 0))
                    monitor_timeout = max(0, int(job.monitor_timeout or 0))
                    handler_param = dict(job.handler_param or {})

                last_error_trace = ""
                final_result: dict[str, Any] | None = None
                succeeded = False

                for attempt in range(1, max_attempts + 1):
                    try:
                        async with database.AsyncSessionLocal() as handler_session:
                            coro = spec.func(handler_session, handler_param)
                            if monitor_timeout > 0:
                                raw_res = await asyncio.wait_for(coro, timeout=monitor_timeout)
                            else:
                                raw_res = await coro
                            await handler_session.commit()

                        if spec.name == "db_backup" and raw_res.get("status") == BackupStatus.FAILED.value:
                            raise RuntimeError(raw_res.get("error_msg") or "数据库备份失败")

                        final_result = raw_res
                        succeeded = True
                        break
                    except Exception as exc:
                        last_error_trace = traceback.format_exc()
                        logger.warning(
                            f"定时任务 [{job.name}] ({spec.name}) 第 {attempt}/{max_attempts} 次执行失败: {exc}"
                        )
                        if attempt < max_attempts and retry_interval > 0:
                            await asyncio.sleep(retry_interval)

                end_time = datetime.now(timezone.utc)
                duration_ms = max(0, int((end_time - begin_time).total_seconds() * 1000))

                async with database.AsyncSessionLocal() as update_session:
                    log_row = await update_session.scalar(select(JobLog).where(JobLog.id == job_log.id))
                    if log_row is not None:
                        log_row.end_time = end_time
                        log_row.duration = duration_ms
                        if succeeded:
                            log_row.status = JobStatus.SUCCESS.value
                            log_row.result = str(final_result)
                        else:
                            log_row.status = JobStatus.FAILED.value
                            log_row.result = last_error_trace
                        await update_session.commit()
                        await update_session.refresh(log_row)
                    return log_row
            finally:
                await lock_conn.scalar(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})

    async def tick_once(self, now: datetime | None = None) -> list[int]:
        """扫描一次启用中的定时任务，触发到达 Cron 分钟窗口的任务并返回触发的 job_id 列表。"""
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        else:
            current = current.astimezone(timezone.utc)
        tick_minute = current.replace(second=0, microsecond=0)

        async with database.AsyncSessionLocal() as session:
            jobs = list(
                (await session.scalars(select(ScheduledJob).where(ScheduledJob.status == JobStatus.NORMAL.value))).all()
            )

        triggered_ids: list[int] = []
        for job in jobs:
            if self._last_dispatched_minute.get(job.id) == tick_minute:
                continue
            try:
                schedule = validate_cron(job.cron_expression)
            except ValueError as exc:
                logger.error(f"任务 [{job.name}] Cron 表达式非法，已跳过: {exc}")
                continue
            if schedule.matches(tick_minute):
                self._last_dispatched_minute[job.id] = tick_minute
                await self.execute_job(job.id, trigger_type="schedule", tick_minute=tick_minute)
                triggered_ids.append(job.id)
        return triggered_ids

    async def _run_loop(self) -> None:
        assert self._stop_event is not None
        logger.info(f"轻量异步 Cron 调度器已启动（轮询间隔 {self.tick_seconds}s）")
        while not self._stop_event.is_set():
            try:
                await self.tick_once()
            except Exception as exc:
                logger.exception(f"调度器轮询异常: {exc}")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.tick_seconds)
            except asyncio.TimeoutError:
                continue
        logger.info("轻量异步 Cron 调度器已停止")

    async def start(self) -> None:
        """启动调度循环后台任务（受 settings.ENABLE_SCHEDULER 控制）。"""
        if not settings.ENABLE_SCHEDULER:
            logger.info("settings.ENABLE_SCHEDULER=False，跳过启动 Cron 调度器")
            return
        if self._task is not None and not self._task.done():
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._run_loop(), name="async-cron-scheduler")

    async def stop(self) -> None:
        """优雅停止调度循环后台任务。"""
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        self._stop_event = None


scheduler = AsyncCronScheduler()


async def start_scheduler() -> None:
    """应用 lifespan 启动钩子：启动全局 Cron 调度器。"""
    await scheduler.start()


async def stop_scheduler() -> None:
    """应用 lifespan 关闭钩子：优雅停止全局 Cron 调度器。"""
    await scheduler.stop()
