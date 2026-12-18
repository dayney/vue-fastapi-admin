from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, DateTime, SmallInteger, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IDMixin
from .enums import ErrorProcessStatus, LoginResult, LoginType, OperateType


class LoginLog(Base, IDMixin):
    """系统登录日志表模型。"""

    __tablename__ = "login_log"

    log_type: Mapped[int] = mapped_column(
        SmallInteger, default=LoginType.LOGIN.value, index=True, comment="日志类型(1登录 2登出 3强退 4过期)"
    )
    trace_id: Mapped[str] = mapped_column(String(64), default="", index=True, comment="链路追踪ID")
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="用户ID")
    username: Mapped[str] = mapped_column(String(64), default="", index=True, comment="用户账号")
    result: Mapped[int] = mapped_column(SmallInteger, default=LoginResult.SUCCESS.value, index=True, comment="登录结果")
    fail_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, comment="失败原因")
    user_ip: Mapped[str] = mapped_column(String(64), default="", comment="用户IP")
    user_agent: Mapped[str] = mapped_column(String(512), default="", comment="User-Agent")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True, comment="创建时间"
    )


class OperateLog(Base, IDMixin):
    """业务操作日志表模型。"""

    __tablename__ = "operate_log"

    trace_id: Mapped[str] = mapped_column(String(64), default="", index=True, comment="链路追踪ID")
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="用户ID")
    username: Mapped[str] = mapped_column(String(64), default="", index=True, comment="用户账号")
    type: Mapped[str] = mapped_column(String(64), default="", index=True, comment="操作模块类型")
    sub_type: Mapped[int] = mapped_column(
        SmallInteger, default=OperateType.OTHER.value, index=True, comment="操作子类型"
    )
    biz_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True, comment="业务对象ID")
    action: Mapped[str] = mapped_column(String(500), default="", comment="操作描述")
    success: Mapped[bool] = mapped_column(Boolean, default=True, index=True, comment="是否成功")
    extra: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="扩展信息")
    request_method: Mapped[str] = mapped_column(String(10), default="", comment="请求方法")
    request_url: Mapped[str] = mapped_column(String(500), default="", comment="请求URL")
    user_ip: Mapped[str] = mapped_column(String(64), default="", comment="用户IP")
    user_agent: Mapped[str] = mapped_column(String(512), default="", comment="User-Agent")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True, comment="创建时间"
    )


class ErrorLog(Base, IDMixin):
    """系统未捕获异常日志表模型。"""

    __tablename__ = "error_log"

    trace_id: Mapped[str] = mapped_column(String(64), default="", index=True, comment="链路追踪ID")
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="用户ID")
    request_method: Mapped[str] = mapped_column(String(10), default="", comment="请求方法")
    request_url: Mapped[str] = mapped_column(String(500), default="", comment="请求URL")
    request_params: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="请求参数")
    user_ip: Mapped[str] = mapped_column(String(64), default="", comment="用户IP")
    user_agent: Mapped[str] = mapped_column(String(512), default="", comment="User-Agent")
    exception_name: Mapped[str] = mapped_column(String(128), default="", index=True, comment="异常类名")
    exception_message: Mapped[str] = mapped_column(Text, default="", comment="异常信息")
    exception_stack_trace: Mapped[str] = mapped_column(Text, default="", comment="异常堆栈")
    process_status: Mapped[int] = mapped_column(
        SmallInteger,
        default=ErrorProcessStatus.UNPROCESSED.value,
        server_default=text("0"),
        index=True,
        comment="处理状态(0未处理 1已处理 2已忽略)",
    )
    process_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, comment="处理时间")
    process_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, comment="处理人ID")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True, comment="创建时间"
    )
