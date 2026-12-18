import asyncio
import os
import platform
import re
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import database
from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import DependAuth
from app.models.admin import User
from app.models.base import orm_to_dict
from app.models.enums import CommonStatus, ErrorProcessStatus, LoginResult, LoginType
from app.models.job import DbBackup
from app.models.log import ErrorLog, LoginLog, OperateLog
from app.models.notice import NotifyMessage
from app.models.security import UserSession
from app.schemas.base import Fail, Success
from app.settings.config import settings

APP_START_TIME = datetime.now(timezone.utc)
_APP_START_MONOTONIC = time.monotonic()

health_router = APIRouter()
router = APIRouter()


def _resolve_dir_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return Path(settings.BASE_DIR) / path


def _check_dir_writable(raw_path: str) -> tuple[bool, str]:
    """同步探针：确保目录存在且支持写入并清理临时探针文件。"""
    target_dir = _resolve_dir_path(raw_path)
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        probe_file = target_dir / f".ready_probe_{uuid.uuid4().hex}"
        probe_file.write_bytes(b"1")
        probe_file.unlink()
        return True, "ok"
    except Exception as exc:
        return False, str(exc)


def _existing_ancestor(path: Path) -> Path:
    current = path
    while not current.exists() and current.parent != current:
        current = current.parent
    return current


def _collect_disk_usage_for(label: str, path: Path) -> dict[str, Any]:
    target = _existing_ancestor(path)
    usage = shutil.disk_usage(target)
    usage_percent = round((usage.used / usage.total) * 100, 2) if usage.total > 0 else 0.0
    return {
        "label": label,
        "path": str(path),
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "usage_percent": usage_percent,
    }


def _collect_linux_memory() -> dict[str, Any]:
    meminfo: dict[str, int] = {}
    with Path("/proc/meminfo").open("r", encoding="utf-8") as fh:
        for line in fh:
            if ":" not in line:
                continue
            key, val_part = line.split(":", 1)
            tokens = val_part.strip().split()
            if tokens and tokens[0].isdigit():
                meminfo[key] = int(tokens[0]) * 1024

    total_bytes = meminfo.get("MemTotal", 0)
    if "MemAvailable" in meminfo:
        available_bytes = meminfo["MemAvailable"]
    else:
        available_bytes = meminfo.get("MemFree", 0) + meminfo.get("Buffers", 0) + meminfo.get("Cached", 0)
    used_bytes = max(0, total_bytes - available_bytes)
    usage_percent = round((used_bytes / total_bytes) * 100, 2) if total_bytes > 0 else 0.0
    return {
        "total_bytes": total_bytes,
        "used_bytes": used_bytes,
        "available_bytes": available_bytes,
        "usage_percent": usage_percent,
    }


def _collect_macos_memory() -> dict[str, Any]:
    sysctl_out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
    total_bytes = int(sysctl_out)
    vm_out = subprocess.check_output(["vm_stat"], text=True)

    page_size = os.sysconf("SC_PAGE_SIZE")
    first_line = vm_out.splitlines()[0] if vm_out else ""
    page_match = re.search(r"page size of (\d+) bytes", first_line)
    if page_match:
        page_size = int(page_match.group(1))

    pages: dict[str, int] = {}
    for line in vm_out.splitlines()[1:]:
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        digits = val.strip().rstrip(".")
        if digits.isdigit():
            pages[key.strip()] = int(digits)

    free_pages = pages.get("Pages free", 0) + pages.get("Pages inactive", 0) + pages.get("Pages speculative", 0)
    available_bytes = min(total_bytes, free_pages * page_size)
    used_bytes = max(0, total_bytes - available_bytes)
    usage_percent = round((used_bytes / total_bytes) * 100, 2) if total_bytes > 0 else 0.0
    return {
        "total_bytes": total_bytes,
        "used_bytes": used_bytes,
        "available_bytes": available_bytes,
        "usage_percent": usage_percent,
    }


def _collect_system_metrics() -> dict[str, Any]:
    """同步采集 CPU、内存与磁盘使用率（放入线程池避免阻塞事件循环）。"""
    system_name = platform.system()
    if system_name == "Linux" and Path("/proc/meminfo").exists():
        memory = _collect_linux_memory()
    elif system_name == "Darwin":
        memory = _collect_macos_memory()
    else:
        memory = {"total_bytes": 0, "used_bytes": 0, "available_bytes": 0, "usage_percent": 0.0}

    try:
        load_avg = [round(v, 2) for v in os.getloadavg()]
    except (OSError, AttributeError):
        load_avg = None

    disks = [
        _collect_disk_usage_for("app", Path(settings.BASE_DIR)),
        _collect_disk_usage_for("storage", _resolve_dir_path(settings.STORAGE_DIR)),
        _collect_disk_usage_for("backup", _resolve_dir_path(settings.BACKUP_DIR)),
    ]

    return {
        "cpu": {
            "cores": os.cpu_count() or 1,
            "load_avg": load_avg,
            "arch": platform.machine(),
        },
        "memory": memory,
        "disks": disks,
        "runtime": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "system": system_name,
            "pid": os.getpid(),
        },
    }


def _collect_pool_status() -> dict[str, Any]:
    pool = database.engine.pool
    pool_info: dict[str, Any] = {"pool_type": type(pool).__name__}
    for attr in ("size", "checkedin", "checkedout", "overflow"):
        fn = getattr(pool, attr, None)
        if callable(fn):
            pool_info[attr] = int(fn())
    return pool_info


@health_router.get("/health", summary="服务存活探针")
async def health_check():
    """免鉴权存活检查接口。"""
    return Success(data={"status": "ok"})


@health_router.get("/ready", summary="服务就绪探针")
async def readiness_check(session: AsyncSession = Depends(get_session)):
    """免鉴权就绪检查接口：校验数据库连通性与上传/备份目录可写。"""
    db_ok = True
    db_detail = "ok"
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_detail = str(exc)

    storage_ok, storage_detail = await asyncio.to_thread(_check_dir_writable, settings.STORAGE_DIR)
    backup_ok, backup_detail = await asyncio.to_thread(_check_dir_writable, settings.BACKUP_DIR)

    payload = {
        "status": "ready" if (db_ok and storage_ok and backup_ok) else "not_ready",
        "database": db_detail,
        "storage": storage_detail,
        "backup": backup_detail,
    }
    if db_ok and storage_ok and backup_ok:
        return Success(data=payload)
    return Fail(code=503, msg="服务尚未就绪", data=payload)


@router.get("/server", summary="查看服务监控信息")
async def get_server_monitor(session: AsyncSession = Depends(get_session)):
    """采集 CPU、内存、磁盘、Python/PG 版本、库大小、连接池与应用运行时长。"""
    sys_metrics = await asyncio.to_thread(_collect_system_metrics)

    pg_version = str((await session.scalar(text("SELECT version()"))) or "")
    db_name = str((await session.scalar(text("SELECT current_database()"))) or "")
    db_size_bytes = int((await session.scalar(text("SELECT pg_database_size(current_database())"))) or 0)

    data = {
        **sys_metrics,
        "database": {
            "name": db_name,
            "version": pg_version,
            "size_bytes": db_size_bytes,
            "pool": _collect_pool_status(),
        },
        "app": {
            "name": settings.APP_TITLE,
            "version": settings.VERSION,
            "started_at": APP_START_TIME.strftime(settings.DATETIME_FORMAT),
            "uptime_seconds": int(time.monotonic() - _APP_START_MONOTONIC),
        },
    }
    return Success(data=data)


@router.get("/dashboard", summary="查看工作台统计数据", dependencies=[DependAuth])
async def get_dashboard_summary(session: AsyncSession = Depends(get_session)):
    """返回工作台首页所需的真实业务与运维统计数据。"""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    trend_start = today_start - timedelta(days=6)
    current_user_id = CTX_USER_ID.get()

    active_user_count = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.deleted_at.is_(None), User.status == CommonStatus.NORMAL.value)
            )
        )
        or 0
    )
    total_user_count = int(
        (await session.scalar(select(func.count()).select_from(User).where(User.deleted_at.is_(None)))) or 0
    )
    online_session_count = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(UserSession)
                .where(UserSession.revoked_at.is_(None), UserSession.expires_at > now)
            )
        )
        or 0
    )
    today_login_count = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(LoginLog)
                .where(LoginLog.log_type == LoginType.LOGIN.value, LoginLog.created_at >= today_start)
            )
        )
        or 0
    )
    unprocessed_error_count = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(ErrorLog)
                .where(ErrorLog.process_status == ErrorProcessStatus.UNPROCESSED.value)
            )
        )
        or 0
    )
    unread_notify_count = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(NotifyMessage)
                .where(NotifyMessage.user_id == current_user_id, NotifyMessage.read_status.is_(False))
            )
        )
        or 0
    )

    latest_backup_obj = await session.scalar(
        select(DbBackup).order_by(DbBackup.created_at.desc(), DbBackup.id.desc()).limit(1)
    )
    latest_backup = orm_to_dict(latest_backup_obj) if latest_backup_obj is not None else None

    day_expr = func.date_trunc("day", LoginLog.created_at)
    trend_stmt = (
        select(
            day_expr.label("day"),
            func.sum(case((LoginLog.result == LoginResult.SUCCESS.value, 1), else_=0)).label("success_count"),
            func.sum(case((LoginLog.result != LoginResult.SUCCESS.value, 1), else_=0)).label("fail_count"),
            func.count().label("total_count"),
        )
        .where(LoginLog.log_type == LoginType.LOGIN.value, LoginLog.created_at >= trend_start)
        .group_by(day_expr)
        .order_by(day_expr)
    )
    trend_rows = (await session.execute(trend_stmt)).all()
    trend_by_day: dict[str, dict[str, int]] = {}
    for row in trend_rows:
        day_str = row.day.strftime("%Y-%m-%d")
        trend_by_day[day_str] = {
            "success_count": int(row.success_count or 0),
            "fail_count": int(row.fail_count or 0),
            "total_count": int(row.total_count or 0),
        }

    login_trend_7d: list[dict[str, Any]] = []
    for offset in range(7):
        cur_day = (trend_start + timedelta(days=offset)).strftime("%Y-%m-%d")
        counts = trend_by_day.get(cur_day, {"success_count": 0, "fail_count": 0, "total_count": 0})
        login_trend_7d.append({"date": cur_day, **counts})

    recent_ops = (
        await session.scalars(select(OperateLog).order_by(OperateLog.created_at.desc(), OperateLog.id.desc()).limit(5))
    ).all()
    recent_operate_logs = [orm_to_dict(item) for item in recent_ops]

    return Success(
        data={
            "active_user_count": active_user_count,
            "total_user_count": total_user_count,
            "online_session_count": online_session_count,
            "today_login_count": today_login_count,
            "unprocessed_error_count": unprocessed_error_count,
            "unread_notify_count": unread_notify_count,
            "latest_backup": latest_backup,
            "login_trend_7d": login_trend_7d,
            "recent_operate_logs": recent_operate_logs,
        }
    )
