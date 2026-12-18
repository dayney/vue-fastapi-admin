import re
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import CommonStatus, MenuType

# 权限标识正则：至少两段冒号分隔，首段小写字母开头，后续段允许小写字母/数字/下划线/中划线
PERMS_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(:[a-z0-9_-]+)+$")


def validate_perms(value: Any) -> Optional[str]:
    """归一化并校验 perms 字段：去除首尾空白，空串转 None，非空校验正则。"""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("perms 必须为字符串")
    stripped = value.strip()
    if not stripped:
        return None
    if not PERMS_PATTERN.match(stripped):
        raise ValueError("perms 格式无效，必须符合 ^[a-z][a-z0-9_]*(:[a-z0-9_-]+)+$")
    return stripped


class BaseMenu(BaseModel):
    """菜单出参基础模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    path: str = ""
    remark: Optional[dict[str, Any]] = None
    menu_type: Optional[MenuType] = None
    perms: Optional[str] = None
    icon: Optional[str] = None
    sort: int = 0
    parent_id: int = 0
    status: int = CommonStatus.NORMAL.value
    is_hidden: bool = False
    component: str = ""
    component_name: Optional[str] = None
    keepalive: bool = True
    always_show: bool = False
    is_builtin: bool = False
    redirect: Optional[str] = None
    children: Optional[list["BaseMenu"]] = None


class MenuCreate(BaseModel):
    """创建菜单/按钮/页签入参模型，按资源层级矩阵执行 Fail-Fast 校验。"""

    menu_type: MenuType = Field(default=MenuType.CATALOG)
    name: str = Field(..., min_length=1, max_length=50, examples=["用户管理"])
    perms: Optional[str] = Field(default=None, max_length=100, examples=["system:user:create"])
    remark: Optional[dict[str, Any]] = Field(default=None)
    icon: Optional[str] = Field(default="ph:user-list-bold", max_length=100)
    path: str = Field(default="", max_length=100, examples=["/system/user"])
    sort: int = Field(default=0, examples=[1])
    parent_id: int = Field(default=0, examples=[0])
    status: int = Field(default=CommonStatus.NORMAL.value)
    is_hidden: bool = Field(default=False)
    component: str = Field(default="", max_length=100, examples=["/system/user"])
    component_name: Optional[str] = Field(default=None, max_length=100)
    keepalive: bool = Field(default=True)
    always_show: bool = Field(default=False)
    redirect: Optional[str] = Field(default=None, max_length=100)
    api_ids: Optional[list[int]] = Field(default=None, description="绑定的后端API ID列表")

    @field_validator("perms", mode="before")
    @classmethod
    def _normalize_perms(cls, value: Any) -> Optional[str]:
        return validate_perms(value)

    @field_validator("sort", "parent_id", mode="before")
    @classmethod
    def _default_int_if_none(cls, value: Any) -> int:
        return 0 if value is None else value

    @field_validator("status", mode="before")
    @classmethod
    def _default_status_if_none(cls, value: Any) -> int:
        return CommonStatus.NORMAL.value if value is None else value

    @field_validator("is_hidden", "always_show", mode="before")
    @classmethod
    def _default_false_if_none(cls, value: Any) -> bool:
        return False if value is None else value

    @field_validator("keepalive", mode="before")
    @classmethod
    def _default_keepalive_if_none(cls, value: Any) -> bool:
        return True if value is None else value

    @field_validator("path", "component", mode="before")
    @classmethod
    def _default_str_if_none(cls, value: Any) -> str:
        return "" if value is None else value

    @model_validator(mode="after")
    def _validate_menu_matrix(self) -> "MenuCreate":
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("菜单名称不能为空")

        path_val = self.path.strip()
        component_val = self.component.strip()

        if self.menu_type in (MenuType.BUTTON, MenuType.TAB):
            if not self.perms:
                raise ValueError("button/tab 类型必须填写 perms 权限标识")
            if self.parent_id <= 0:
                raise ValueError("button/tab 类型必须挂载在有效的父级菜单下 (parent_id > 0)")
            self.path = ""
            self.component = ""
            self.is_hidden = False
            self.keepalive = False
            self.redirect = None
            return self

        if self.menu_type == MenuType.MENU:
            if not path_val:
                raise ValueError("menu 类型必须填写 path")
            if not component_val:
                raise ValueError("menu 类型必须填写 component")
            self.path = path_val
            self.component = component_val
            return self

        # MenuType.CATALOG
        if not path_val:
            raise ValueError("catalog 类型必须填写 path")
        self.path = path_val
        self.component = component_val or "Layout"
        return self


class MenuUpdate(BaseModel):
    """更新菜单/按钮/页签入参模型（与原记录合并后的层级校验由 Controller 执行）。"""

    id: int
    menu_type: Optional[MenuType] = Field(default=None, examples=[MenuType.CATALOG.value])
    name: Optional[str] = Field(default=None, max_length=50, examples=["用户管理"])
    perms: Optional[str] = Field(default=None, max_length=100, examples=["system:user:update"])
    remark: Optional[dict[str, Any]] = Field(default=None)
    icon: Optional[str] = Field(default=None, max_length=100)
    path: Optional[str] = Field(default=None, max_length=100, examples=["/system/user"])
    sort: Optional[int] = Field(default=None, examples=[1])
    parent_id: Optional[int] = Field(default=None, examples=[0])
    status: Optional[int] = Field(default=None)
    is_hidden: Optional[bool] = Field(default=None)
    component: Optional[str] = Field(default=None, max_length=100, examples=["/system/user"])
    component_name: Optional[str] = Field(default=None, max_length=100)
    keepalive: Optional[bool] = Field(default=None)
    always_show: Optional[bool] = Field(default=None)
    redirect: Optional[str] = Field(default=None, max_length=100)
    api_ids: Optional[list[int]] = Field(default=None, description="绑定的后端API ID列表")

    @field_validator("perms", mode="before")
    @classmethod
    def _normalize_perms(cls, value: Any) -> Optional[str]:
        return validate_perms(value)
