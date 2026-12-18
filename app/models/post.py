from typing import TYPE_CHECKING, Optional

from sqlalchemy import BigInteger, Column, ForeignKey, Index, Integer, SmallInteger, String, Table, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import AuditMixin, Base, IDMixin, SoftDeleteMixin, TimestampMixin
from .enums import CommonStatus

if TYPE_CHECKING:
    from .admin import User

# 用户-岗位多对多关联表（联合主键 + 级联删除）
user_post = Table(
    "user_post",
    Base.metadata,
    Column("user_id", BigInteger, ForeignKey("user.id", ondelete="CASCADE"), primary_key=True),
    Column("post_id", BigInteger, ForeignKey("post.id", ondelete="CASCADE"), primary_key=True),
)


class Post(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """岗位信息表模型。"""

    __tablename__ = "post"
    __table_args__ = (
        Index(
            "uq_post_code_not_deleted",
            "code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_post_name_not_deleted",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    code: Mapped[str] = mapped_column(String(64), index=True, comment="岗位编码")
    name: Mapped[str] = mapped_column(String(50), index=True, comment="岗位名称")
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), index=True, comment="排序")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    remark: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")

    users: Mapped[list["User"]] = relationship(secondary=user_post, back_populates="posts", lazy="raise")
