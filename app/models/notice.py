from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, SmallInteger, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import AuditMixin, Base, IDMixin, SoftDeleteMixin, TimestampMixin
from .enums import CommonStatus, NoticeType


class Notice(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """通知公告表模型。"""

    __tablename__ = "notice"

    title: Mapped[str] = mapped_column(String(200), comment="公告标题")
    content: Mapped[str] = mapped_column(Text, default="", comment="公告内容")
    type: Mapped[int] = mapped_column(
        SmallInteger, default=NoticeType.NOTICE.value, index=True, comment="公告类型(1通知 2公告)"
    )
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    is_top: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), comment="是否置顶")
    target_scope: Mapped[str] = mapped_column(String(20), default="all", comment="发布范围(all/dept/role/user)")
    target_ids: Mapped[Optional[list[int]]] = mapped_column(JSONB, nullable=True, comment="目标ID列表")
    publish_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True, comment="发布时间"
    )


class NotifyTemplate(Base, IDMixin, TimestampMixin, AuditMixin):
    """站内信模板表模型。"""

    __tablename__ = "notify_template"

    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, comment="模板编码")
    name: Mapped[str] = mapped_column(String(100), comment="模板名称")
    nickname: Mapped[str] = mapped_column(String(64), default="系统通知", comment="发送人名称")
    content: Mapped[str] = mapped_column(Text, comment="模板内容")
    type: Mapped[int] = mapped_column(SmallInteger, default=NoticeType.NOTICE.value, comment="消息类型(1通知 2公告)")
    params: Mapped[Optional[list[str]]] = mapped_column(JSONB, nullable=True, comment="模板参数列表")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    is_builtin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否内置"
    )
    remark: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")


class NotifyMessage(Base, IDMixin):
    """站内信消息表模型。"""

    __tablename__ = "notify_message"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), index=True, comment="接收用户ID"
    )
    template_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="模板ID")
    template_code: Mapped[str] = mapped_column(String(64), index=True, comment="模板编码")
    template_nickname: Mapped[str] = mapped_column(String(64), default="系统通知", comment="发送人名称")
    template_content: Mapped[str] = mapped_column(Text, comment="消息内容")
    template_type: Mapped[int] = mapped_column(
        SmallInteger, default=NoticeType.NOTICE.value, comment="消息类型(1通知 2公告)"
    )
    template_params: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="模板参数")
    read_status: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否已读"
    )
    read_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, comment="阅读时间")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True, comment="创建时间"
    )
