from typing import Optional

from sqlalchemy import Boolean, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import AuditMixin, Base, IDMixin, TimestampMixin
from .enums import ConfigValueType


class SysConfig(Base, IDMixin, TimestampMixin, AuditMixin):
    """系统参数与站点配置表模型。"""

    __tablename__ = "sys_config"

    category: Mapped[str] = mapped_column(String(50), default="sys", index=True, comment="配置分类")
    type: Mapped[str] = mapped_column(String(32), default="builtin", index=True, comment="参数类型(builtin/custom)")
    name: Mapped[str] = mapped_column(String(100), comment="参数名称")
    config_key: Mapped[str] = mapped_column(String(100), unique=True, index=True, comment="参数键名")
    value: Mapped[str] = mapped_column(Text, default="", comment="参数键值")
    value_type: Mapped[str] = mapped_column(
        String(20), default=ConfigValueType.STRING.value, comment="值类型(string/number/boolean/json)"
    )
    is_builtin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否内置"
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否公开(免鉴权)"
    )
    visible: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), comment="是否在列表中可见"
    )
    remark: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")
