import asyncio
import tarfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from fastapi.exceptions import HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.notify import send_notify
from app.core.crud import CRUDBase
from app.log import logger
from app.models.admin import User
from app.models.config import SysConfig
from app.models.enums import BackupStatus, CommonStatus
from app.models.job import DbBackup
from app.settings.config import settings


def to_pg_dump_url(raw_url: str) -> str:
    """将 SQLAlchemy asyncpg 连接串转换为 pg_dump 可识别的标准 postgresql:// 连接串。"""
    parsed = urlsplit(raw_url)
    scheme = parsed.scheme
    if scheme.startswith("postgresql+"):
        scheme = "postgresql"
    elif scheme == "postgres":
        scheme = "postgresql"
    return urlunsplit((scheme, parsed.netloc, parsed.path, parsed.query, parsed.fragment))


def mask_db_url(raw_url: str) -> str:
    """对数据库连接串中的密码进行脱敏，禁止明文密码进入日志或错误输出。"""
    parsed = urlsplit(raw_url)
    if not parsed.password:
        return raw_url
    username = parsed.username or ""
    host = parsed.hostname or ""
    port_part = f":{parsed.port}" if parsed.port else ""
    auth_part = f"{username}:***@" if username else "***@"
    return urlunsplit((parsed.scheme, f"{auth_part}{host}{port_part}", parsed.path, parsed.query, parsed.fragment))


def _mask_secrets(text: str, raw_url: str) -> str:
    """脱敏错误输出中可能出现的数据库密码或连接串。"""
    masked = text
    parsed = urlsplit(raw_url)
    if parsed.password:
        masked = masked.replace(parsed.password, "***")
    if raw_url in masked:
        masked = masked.replace(raw_url, mask_db_url(raw_url))
    return masked


def _pack_backup_archive(dump_path: Path, archive_path: Path, storage_dir: Path) -> None:
    """将数据库 dump 文件与上传目录同步打包为 tar.gz（供 asyncio.to_thread 调用）。"""
    with tarfile.open(archive_path, "w:gz") as tar:
        tar.add(dump_path, arcname=dump_path.name)
        if storage_dir.exists():
            tar.add(storage_dir, arcname="uploads")


async def _get_backup_retention_days(session: AsyncSession) -> int:
    """读取系统参数 infra.backup_retention_days（缺失或非法时 Fail-Fast 抛错）。"""
    raw_val = await session.scalar(select(SysConfig.value).where(SysConfig.config_key == "infra.backup_retention_days"))
    if raw_val is None or not str(raw_val).strip():
        raise ValueError("缺少系统参数: infra.backup_retention_days")
    days = int(str(raw_val).strip())
    if days <= 0:
        raise ValueError(f"系统参数 infra.backup_retention_days 必须为正整数，当前值: {raw_val}")
    return days


class BackupController(CRUDBase[DbBackup, BaseModel, BaseModel]):
    """数据库备份控制器。"""

    def __init__(self) -> None:
        super().__init__(model=DbBackup)

    async def cleanup_expired_backups(self, session: AsyncSession, *, exclude_id: int | None = None) -> int:
        """清理超过 infra.backup_retention_days 保留天数的旧备份记录及物理文件。"""
        retention_days = await _get_backup_retention_days(session)
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        stmt = select(DbBackup).where(DbBackup.created_at < cutoff)
        if exclude_id is not None:
            stmt = stmt.where(DbBackup.id != exclude_id)
        expired_rows = list((await session.scalars(stmt)).all())
        if not expired_rows:
            return 0

        expired_ids: list[int] = []
        for row in expired_rows:
            expired_ids.append(row.id)
            if row.file_path:
                Path(row.file_path).unlink(missing_ok=True)

        await session.execute(delete(DbBackup).where(DbBackup.id.in_(expired_ids)))
        await session.flush()
        logger.info(f"自动清理过期数据库备份完成，共清理 {len(expired_ids)} 条记录（保留 {retention_days} 天）")
        return len(expired_ids)

    async def run_backup(
        self,
        session: AsyncSession,
        *,
        trigger_type: str = "manual",
        include_uploads: bool = False,
        created_by: int | None = None,
    ) -> DbBackup:
        """
        异步执行 pg_dump 数据库备份（可选打包上传目录）。
        失败时记录 DbBackup(FAILED) 并向全部活跃超级管理员发送 backup_failed 站内信。
        """
        backup_dir = Path(settings.BACKUP_DIR)
        backup_dir.mkdir(parents=True, exist_ok=True)

        now = datetime.now(timezone.utc)
        stem = f"backup_{now:%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}"
        dump_path = backup_dir / f"{stem}.dump"
        final_path = backup_dir / f"{stem}.tar.gz" if include_uploads else dump_path

        backup = DbBackup(
            filename=final_path.name,
            file_path=str(final_path),
            file_size=0,
            include_uploads=include_uploads,
            trigger_type=trigger_type,
            status=BackupStatus.RUNNING.value,
            duration_ms=0,
            created_by=created_by,
        )
        session.add(backup)
        await session.flush()

        pg_url = to_pg_dump_url(settings.DATABASE_URL)
        masked_url = mask_db_url(pg_url)
        start_perf = time.perf_counter()

        try:
            logger.info(f"开始执行数据库备份 [{backup.filename}] target={masked_url} include_uploads={include_uploads}")
            proc = await asyncio.create_subprocess_exec(
                "pg_dump",
                "-Fc",
                "-f",
                str(dump_path),
                pg_url,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr_bytes = await proc.communicate()
            if proc.returncode != 0:
                stderr_text = _mask_secrets(stderr_bytes.decode("utf-8", errors="replace").strip(), pg_url)
                raise RuntimeError(stderr_text or f"pg_dump 退出码非零: {proc.returncode}")

            if include_uploads:
                storage_dir = Path(settings.STORAGE_DIR)
                await asyncio.to_thread(_pack_backup_archive, dump_path, final_path, storage_dir)
                dump_path.unlink(missing_ok=True)

            backup.file_size = final_path.stat().st_size
            backup.status = BackupStatus.SUCCESS.value
            backup.duration_ms = max(0, int((time.perf_counter() - start_perf) * 1000))
            backup.error_msg = None
            await session.flush()

            await self.cleanup_expired_backups(session, exclude_id=backup.id)
            await session.refresh(backup)
            logger.info(f"数据库备份成功 [{backup.filename}] size={backup.file_size}B duration={backup.duration_ms}ms")
            return backup
        except Exception as exc:
            dump_path.unlink(missing_ok=True)
            if include_uploads:
                final_path.unlink(missing_ok=True)

            error_msg = _mask_secrets(str(exc), pg_url)
            backup.status = BackupStatus.FAILED.value
            backup.duration_ms = max(0, int((time.perf_counter() - start_perf) * 1000))
            backup.error_msg = error_msg
            await session.flush()

            logger.error(f"数据库备份失败 [{backup.filename}]: {error_msg}")

            superuser_ids = list(
                (
                    await session.scalars(
                        select(User.id).where(
                            User.is_superuser.is_(True),
                            User.status == CommonStatus.NORMAL.value,
                            User.deleted_at.is_(None),
                        )
                    )
                ).all()
            )
            if superuser_ids:
                await send_notify(
                    session,
                    user_ids=superuser_ids,
                    template_code="backup_failed",
                    params={
                        "filename": backup.filename,
                        "error_msg": error_msg[:500],
                    },
                )
            await session.refresh(backup)
            return backup

    async def delete_backup(self, session: AsyncSession, *, backup_id: int) -> None:
        """删除数据库备份记录及对应物理文件。"""
        backup = await self.get(session, id=backup_id)
        if backup.file_path:
            Path(backup.file_path).unlink(missing_ok=True)
        await self.remove(session, id=backup_id)

    def build_restore_guide(self, backup: DbBackup) -> dict[str, Any]:
        """生成只读 pg_restore 命令行恢复指引（不提供任何一键覆盖执行）。"""
        if backup.status != BackupStatus.SUCCESS.value:
            raise HTTPException(status_code=400, detail="仅成功状态的备份支持生成恢复指引")

        parsed = urlsplit(to_pg_dump_url(settings.DATABASE_URL))
        host = parsed.hostname or "localhost"
        port = parsed.port or 5432
        username = parsed.username or "postgres"
        dbname = (parsed.path or "/postgres").lstrip("/") or "postgres"

        is_archive = backup.include_uploads or backup.filename.endswith(".tar.gz")
        dump_filename = (
            backup.filename.removesuffix(".tar.gz") + ".dump"
            if backup.filename.endswith(".tar.gz")
            else backup.filename
        )

        steps: list[str] = []
        if is_archive:
            steps.append(f"tar -xzf {backup.filename}")
        steps.append(
            f"pg_restore --clean --if-exists --no-owner -h {host} -p {port} -U {username} -d {dbname} {dump_filename}"
        )
        if is_archive:
            steps.append(f"rsync -av uploads/ {settings.STORAGE_DIR}/")

        safe_new_db_cmd = (
            f"createdb -h {host} -p {port} -U {username} {dbname}_restore && "
            f"pg_restore --no-owner -h {host} -p {port} -U {username} -d {dbname}_restore {dump_filename}"
        )

        return {
            "backup_id": backup.id,
            "filename": backup.filename,
            "include_uploads": backup.include_uploads,
            "host": host,
            "port": port,
            "username": username,
            "database": dbname,
            "commands": steps,
            "restore_to_new_db_command": safe_new_db_cmd,
            "warning": "为防止生产数据误覆盖，系统不提供界面一键恢复，请运维人员确认停写窗口并在终端手动执行上述命令。",
        }


backup_controller = BackupController()
