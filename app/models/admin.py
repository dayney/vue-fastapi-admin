from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Table,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import AuditMixin, Base, IDMixin, SoftDeleteMixin, TimestampMixin
from .enums import CommonStatus, DataScope, MenuType, UserSex

if TYPE_CHECKING:
    from .post import Post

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

# 菜单/按钮-后端接口多对多关联表（联合主键 + 级联删除）
menu_api = Table(
    "menu_api",
    Base.metadata,
    Column("menu_id", BigInteger, ForeignKey("menu.id", ondelete="CASCADE"), primary_key=True),
    Column("api_id", BigInteger, ForeignKey("api.id", ondelete="CASCADE"), primary_key=True),
)


class User(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """系统用户表模型。"""

    __tablename__ = "user"
    __table_args__ = (
        Index(
            "uq_user_username_not_deleted",
            "username",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_user_email_not_deleted",
            "email",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    username: Mapped[str] = mapped_column(String(20), index=True, comment="用户名称")
    alias: Mapped[Optional[str]] = mapped_column(String(30), nullable=True, index=True, comment="姓名")
    nickname: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, comment="用户昵称")
    email: Mapped[str] = mapped_column(String(255), index=True, comment="邮箱")
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True, comment="电话")
    sex: Mapped[int] = mapped_column(
        SmallInteger, default=UserSex.UNKNOWN.value, server_default=text("0"), comment="性别"
    )
    avatar_file_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, comment="头像文件ID")
    password: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, comment="密码")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, index=True, comment="是否为超级管理员")
    last_login: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True, comment="最后登录时间"
    )
    login_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, comment="最后登录IP")
    login_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="最后登录日期"
    )
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), comment="是否强制修改密码"
    )
    password_updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="密码最后修改时间"
    )
    expire_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True, comment="账号有效期"
    )
    preferences: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True, comment="个人偏好配置")
    token_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default=text("1"), nullable=False, comment="令牌版本号"
    )
    remark: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")
    dept_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("dept.id", ondelete="SET NULL", use_alter=True, name="fk_user_dept_id"),
        nullable=True,
        index=True,
        comment="部门ID",
    )

    roles: Mapped[list["Role"]] = relationship(secondary=user_role, back_populates="users", lazy="raise")
    posts: Mapped[list["Post"]] = relationship(secondary="user_post", back_populates="users", lazy="raise")


class Role(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """系统角色表模型。"""

    __tablename__ = "role"
    __table_args__ = (
        Index(
            "uq_role_name_not_deleted",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_role_code_not_deleted",
            "code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    name: Mapped[str] = mapped_column(String(20), index=True, comment="角色名称")
    code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True, comment="角色编码")
    desc: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="角色描述")
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), index=True, comment="排序")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    data_scope: Mapped[int] = mapped_column(
        SmallInteger,
        default=DataScope.ALL.value,
        server_default=text("1"),
        comment="数据范围(1全部 2自定 3本部门 4本部门及以下 5仅本人)",
    )
    data_scope_dept_ids: Mapped[Optional[list[int]]] = mapped_column(
        JSONB, nullable=True, comment="自定义数据权限部门ID列表"
    )
    is_builtin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否内置"
    )
    remark: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")

    users: Mapped[list["User"]] = relationship(secondary=user_role, back_populates="roles", lazy="raise")
    menus: Mapped[list["Menu"]] = relationship(secondary=role_menu, back_populates="roles", lazy="raise")
    apis: Mapped[list["Api"]] = relationship(secondary=role_api, back_populates="roles", lazy="raise")


class Api(Base, IDMixin, TimestampMixin, AuditMixin):
    """后端接口权限表模型。"""

    __tablename__ = "api"
    __table_args__ = (Index("ix_api_method_path", "method", "path"),)

    path: Mapped[str] = mapped_column(String(100), index=True, comment="API路径")
    method: Mapped[str] = mapped_column(String(10), index=True, comment="请求方法")
    summary: Mapped[str] = mapped_column(String(500), index=True, comment="请求简介")
    tags: Mapped[str] = mapped_column(String(100), index=True, comment="API标签")
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否免权限(仅需登录)"
    )

    roles: Mapped[list["Role"]] = relationship(secondary=role_api, back_populates="apis", lazy="raise")
    menus: Mapped[list["Menu"]] = relationship(secondary=menu_api, back_populates="apis", lazy="raise")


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
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), index=True, comment="排序")
    parent_id: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="父菜单ID")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否隐藏")
    component: Mapped[str] = mapped_column(String(100), default="", comment="组件")
    component_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, comment="组件名称")
    keepalive: Mapped[bool] = mapped_column(Boolean, default=True, comment="存活")
    always_show: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), comment="总是显示")
    is_builtin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), index=True, comment="是否内置"
    )
    redirect: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, comment="重定向")

    roles: Mapped[list["Role"]] = relationship(secondary=role_menu, back_populates="menus", lazy="raise")
    apis: Mapped[list["Api"]] = relationship(secondary=menu_api, back_populates="menus", lazy="raise")


class Dept(Base, IDMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """组织部门表模型。"""

    __tablename__ = "dept"
    __table_args__ = (
        Index(
            "uq_dept_name_not_deleted",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    name: Mapped[str] = mapped_column(String(20), index=True, comment="部门名称")
    desc: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, comment="备注")
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), index=True, comment="排序")
    parent_id: Mapped[int] = mapped_column(Integer, default=0, index=True, comment="父部门ID")
    leader_user_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("user.id", ondelete="SET NULL", use_alter=True, name="fk_dept_leader_user_id"),
        nullable=True,
        index=True,
        comment="负责人ID",
    )
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, comment="联系电话")
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, comment="邮箱")
    status: Mapped[int] = mapped_column(
        SmallInteger,
        default=CommonStatus.NORMAL.value,
        server_default=text("0"),
        index=True,
        comment="状态(0正常 1停用)",
    )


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
    trace_id: Mapped[str] = mapped_column(
        String(64), default="", server_default=text("''"), index=True, comment="链路追踪ID"
    )
    user_ip: Mapped[str] = mapped_column(String(64), default="", server_default=text("''"), comment="用户IP")
    user_agent: Mapped[str] = mapped_column(String(512), default="", server_default=text("''"), comment="User-Agent")
