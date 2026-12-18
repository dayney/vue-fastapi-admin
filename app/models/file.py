from typing import Optional

from sqlalchemy import BigInteger, Boolean, String, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import AuditMixin, Base, IDMixin, TimestampMixin


class FileRecord(Base, IDMixin, TimestampMixin, AuditMixin):
    """文件管理记录表模型。"""

    __tablename__ = "file_record"

    name: Mapped[str] = mapped_column(String(255), comment="原文件名")
    storage_path: Mapped[str] = mapped_column(String(500), comment="存储路径")
    url: Mapped[str] = mapped_column(String(500), comment="访问URL")
    mime_type: Mapped[str] = mapped_column(String(128), default="", comment="MIME类型")
    size: Mapped[int] = mapped_column(BigInteger, default=0, comment="文件大小(字节)")
    sha256: Mapped[str] = mapped_column(String(64), default="", index=True, comment="SHA256摘要")
    storage: Mapped[str] = mapped_column(String(32), default="local", comment="存储后端")
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否公开访问"
    )
    biz_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True, comment="业务类型")
    biz_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True, comment="业务对象ID")
