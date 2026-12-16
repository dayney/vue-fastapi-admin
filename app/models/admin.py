from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Table, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.schemas.menus import MenuType

from .base import Base, IDMixin, TimestampMixin

# 用户-角色多对多关联表（联合主键 + 级联删除）
user_role = Table(
    "user_role",
    Base.metadata,
    Column("user_id", BigInteger, ForeignKey("user.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", BigInteger, ForeignKey("role.id", ondelete="CASCADE"), primary_key=True),
)

# 角色-菜单/控件多对多关联表（联合主键 + 级联删除）
role_menu = Table(
    "role_menu",
    Base.metadata,
    Column("role_id", BigInteger, ForeignKey("role.id", ondelete="CASCADE"), primary_key=True),
    Column("menu_id", BigInteger, ForeignKey("menu.id", ondelete="CASCADE"), primary_key=True),
)

# 角色-后端接口多对多关联表（联合主键 + 级联删除）
role_api = Table(
    "role_api",
    Base.metadata,
    Column("role_id", BigInteger, ForeignKey("role.id", ondelete="CASCADE"), primary_key=True),
    Column("api_id", BigInteger, ForeignKey("api.id", ondelete="CASCADE"), primary_key=True),
)


class User(Base, IDMixin, TimestampMixin):
    """系统用户表模型。"""

    __tablename__ = "user"

    username: Mapped[str] = mapped_column(String(20), unique=True, index=True, comment="用户名称")
    alias: Mapped[Optional[str]] = mapped_column(String(30), nullable=True, index=True, comment="姓名")
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, comment="邮箱")
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True, comment="电话")
    password: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, comment="密码")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, comment="是否激活")
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, index=True, comment="是否为超级管理员")
    last_login: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True, comment="最后登录时间"
    )
    dept_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True, comment="部门ID")

    roles: Mapped[list["Role"]] = relationship(secondary=user_role, back_populates="users", lazy="raise")


class Role(Base, IDMixin, TimestampMixin):
    """系统角色表模型。"""

    __tablename__ = "role"

    name: Mapped[str] = mapped_column(String(20), unique=True, index=True, comment="角色名称")
    desc: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="角色描述")

    users: Mapped[list["User"]] = relationship(secondary=user_role, back_populates="roles", lazy="raise")
    menus: Mapped[list["Menu"]] = relationship(secondary=role_menu, back_populates="roles", lazy="raise")
    apis: Mapped[list["Api"]] = relationship(secondary=role_api, back_populates="roles", lazy="raise")


class Api(Base, IDMixin, TimestampMixin):
    """后端接口权限表模型。"""

    __tablename__ = "api"
    __table_args__ = (Index("ix_api_method_path", "method", "path"),)

    path: Mapped[str] = mapped_column(String(100), index=True, comment="API路径")
    method: Mapped[str] = mapped_column(String(10), index=True, comment="请求方法")
    summary: Mapped[str] = mapped_column(String(500), index=True, comment="请求简介")
    tags: Mapped[str] = mapped_column(String(100), index=True, comment="API标签")

    roles: Mapped[list["Role"]] = relationship(secondary=role_api, back_populates="apis", lazy="raise")


class Menu(Base, IDMixin, TimestampMixin):
    """前端菜单与按钮/页签资源表模型。"""

    __tablename__ = "menu"
    __table_args__ = (
        Index(
            "uq_menu_perms_not_null",
            "perms",
            unique=True,
            postgresql_where=text("perms IS NOT NULL"),
        ),
    )

    name: Mapped[str] = mapped_column(String(50), index=True, comment="菜单名称")
    remark: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="保留字段")
    menu_type: Mapped[str] = mapped_column(String(16), default=MenuType.CATALOG.value, index=True, comment="菜单类型")
    perms: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True, comment="权限标识")
    icon: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, comment="菜单图标")
    path: Mapped[str] = mapped_column(String(100), default="", index=True, comment="菜单路径")
    order: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="排序")
    parent_id: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="父菜单ID")
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), index=True, comment="是否激活"
    )
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否隐藏")
    component: Mapped[str] = mapped_column(String(100), default="", comment="组件")
    keepalive: Mapped[bool] = mapped_column(Boolean, default=True, comment="存活")
    redirect: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, comment="重定向")

    roles: Mapped[list["Role"]] = relationship(secondary=role_menu, back_populates="menus", lazy="raise")


class Dept(Base, IDMixin, TimestampMixin):
    """组织部门表模型。"""

    __tablename__ = "dept"

    name: Mapped[str] = mapped_column(String(20), unique=True, index=True, comment="部门名称")
    desc: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, index=True, comment="软删除标记")
    order: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="排序")
    parent_id: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="父部门ID")


class DeptClosure(Base, IDMixin, TimestampMixin):
    """部门树闭包关系表模型。"""

    __tablename__ = "deptclosure"
    __table_args__ = (Index("ix_deptclosure_ancestor_descendant", "ancestor", "descendant"),)

    ancestor: Mapped[int] = mapped_column(Integer, index=True, comment="父代")
    descendant: Mapped[int] = mapped_column(Integer, index=True, comment="子代")
    level: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="深度")


class AuditLog(Base, IDMixin, TimestampMixin):
    """HTTP 接口操作审计日志表模型。"""

    __tablename__ = "auditlog"

    user_id: Mapped[int] = mapped_column(Integer, index=True, comment="用户ID")
    username: Mapped[str] = mapped_column(String(64), default="", index=True, comment="用户名称")
    module: Mapped[str] = mapped_column(String(64), default="", index=True, comment="功能模块")
    summary: Mapped[str] = mapped_column(String(128), default="", index=True, comment="请求描述")
    method: Mapped[str] = mapped_column(String(10), default="", index=True, comment="请求方法")
    path: Mapped[str] = mapped_column(String(255), default="", index=True, comment="请求路径")
    status: Mapped[int] = mapped_column(Integer, default=-1, index=True, comment="状态码")
    response_time: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="响应时间(单位ms)")
    request_args: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True, comment="请求参数")
    response_body: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True, comment="返回数据")
