from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IDMixin


class UserSession(Base, IDMixin):
    """用户登录会话表模型。"""

    __tablename__ = "user_session"

    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, comment="会话ID")
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), index=True, comment="用户ID"
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(128), index=True, comment="刷新令牌哈希")
    ip: Mapped[str] = mapped_column(String(64), default="", comment="登录IP")
    user_agent: Mapped[str] = mapped_column(String(512), default="", comment="User-Agent")
    last_active_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, comment="最后活跃时间"
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True, comment="过期时间"
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True, comment="吊销时间"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, comment="创建时间"
    )


class LoginCaptcha(Base, IDMixin):
    """图形验证码表模型。"""

    __tablename__ = "login_captcha"

    captcha_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, comment="验证码ID")
    code: Mapped[str] = mapped_column(String(16), comment="验证码文本")
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True, comment="过期时间"
    )
    used: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), comment="是否已使用")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, comment="创建时间"
    )


class PasswordHistory(Base, IDMixin):
    """用户历史密码表模型（防止近期密码重复复用）。"""

    __tablename__ = "password_history"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), index=True, comment="用户ID"
    )
    password_hash: Mapped[str] = mapped_column(String(255), comment="历史密码哈希")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True, comment="创建时间"
    )


class LoginAttempt(Base, IDMixin):
    """登录失败计数与锁定状态表模型。"""

    __tablename__ = "login_attempt"

    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, comment="用户名")
    fail_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), comment="连续失败次数")
    locked_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="锁定截止时间"
    )
    last_fail_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="最后失败时间"
    )
