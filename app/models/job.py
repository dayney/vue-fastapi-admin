from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, SmallInteger, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import AuditMixin, Base, IDMixin, TimestampMixin
from .enums import BackupStatus, JobStatus


class ScheduledJob(Base, IDMixin, TimestampMixin, AuditMixin):
    """定时任务定义表模型。"""

    __tablename__ = "scheduled_job"

    name: Mapped[str] = mapped_column(String(100), unique=True, index=True, comment="任务名称")
    handler_name: Mapped[str] = mapped_column(String(100), index=True, comment="处理器名称")
    handler_param: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="处理器参数")
    cron_expression: Mapped[str] = mapped_column(String(64), comment="Cron表达式")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=JobStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="任务状态(0正常 1暂停)",
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="重试次数")
    retry_interval: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="重试间隔(秒)")
    monitor_timeout: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="监控超时(秒)")
    remark: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")


class JobLog(Base, IDMixin):
    """定时任务执行日志表模型。"""

    __tablename__ = "job_log"

    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scheduled_job.id", ondelete="CASCADE"), index=True, comment="任务ID"
    )
    handler_name: Mapped[str] = mapped_column(String(100), index=True, comment="处理器名称")
    handler_param: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="处理器参数")
    begin_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True, comment="开始时间"
    )
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, comment="结束时间")
    duration: Mapped[int] = mapped_column(Integer, default=0, comment="执行耗时(ms)")
    status: Mapped[int] = mapped_column(
        SmallInteger, default=JobStatus.RUNNING.value, index=True, comment="执行状态(2执行中 3成功 4失败)"
    )
    result: Mapped[Optional[str]] = mapped_column(Text, nullable=True, comment="执行结果或异常堆栈")


class DbBackup(Base, IDMixin):
    """数据库备份记录表模型。"""

    __tablename__ = "db_backup"

    filename: Mapped[str] = mapped_column(String(255), comment="备份文件名")
    file_path: Mapped[str] = mapped_column(String(500), comment="备份文件路径")
    file_size: Mapped[int] = mapped_column(BigInteger, default=0, comment="文件大小(字节)")
    include_uploads: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), comment="是否包含上传目录"
    )
    trigger_type: Mapped[str] = mapped_column(String(20), default="manual", comment="触发方式(manual/schedule)")
    status: Mapped[int] = mapped_column(
        SmallInteger, default=BackupStatus.RUNNING.value, index=True, comment="备份状态(0备份中 1成功 2失败)"
    )
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, comment="耗时(ms)")
    error_msg: Mapped[Optional[str]] = mapped_column(Text, nullable=True, comment="错误信息")
    created_by: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="创建人ID")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True, comment="创建时间"
    )
