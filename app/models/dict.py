from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, SmallInteger, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import AuditMixin, Base, IDMixin, SoftDeleteMixin, TimestampMixin
from .enums import CommonStatus


class DictType(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """数据字典类型表模型。"""

    __tablename__ = "dict_type"

    name: Mapped[str] = mapped_column(String(100), index=True, comment="字典名称")
    type: Mapped[str] = mapped_column(String(100), unique=True, index=True, comment="字典类型")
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


class DictData(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """数据字典项表模型。"""

    __tablename__ = "dict_data"

    dict_type: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("dict_type.type", onupdate="CASCADE", ondelete="CASCADE", name="fk_dict_data_dict_type"),
        index=True,
        comment="字典类型",
    )
    label: Mapped[str] = mapped_column(String(100), comment="字典标签")
    value: Mapped[str] = mapped_column(String(100), comment="字典键值")
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), index=True, comment="排序")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    color_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, comment="颜色类型")
    css_class: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, comment="样式属性")
    label_i18n: Mapped[Optional[dict[str, str]]] = mapped_column(JSONB, nullable=True, comment="国际化标签")
    is_default: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), comment="是否默认选中"
    )
    remark: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")
