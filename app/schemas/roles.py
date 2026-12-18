from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import CommonStatus, DataScope


class BaseRole(BaseModel):
    id: int
    name: str
    code: Optional[str] = None
    desc: Optional[str] = ""
    sort: int = 0
    status: int = CommonStatus.NORMAL.value
    data_scope: int = DataScope.ALL.value
    data_scope_dept_ids: Optional[list[int]] = None
    is_builtin: bool = False
    remark: Optional[str] = None
    users: Optional[list] = []
    menus: Optional[list] = []
    apis: Optional[list] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class RoleCreate(BaseModel):
    name: str = Field(..., max_length=20, examples=["管理员"])
    code: Optional[str] = Field(default=None, max_length=64, description="角色编码", examples=["admin"])
    desc: str = Field("", max_length=500, examples=["管理员角色"])
    sort: int = Field(0, description="排序")
    status: int = Field(CommonStatus.NORMAL.value, description="状态(0正常 1停用)")
    data_scope: int = Field(DataScope.ALL.value, description="数据范围")
    data_scope_dept_ids: Optional[list[int]] = Field(default=None, description="自定义数据权限部门ID")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")


class RoleUpdate(BaseModel):
    id: int = Field(..., examples=[1])
    name: Optional[str] = Field(default=None, max_length=20, examples=["管理员"])
    code: Optional[str] = Field(default=None, max_length=64, description="角色编码")
    desc: Optional[str] = Field(default=None, max_length=500, examples=["管理员角色"])
    sort: Optional[int] = Field(default=None, description="排序")
    status: Optional[int] = Field(default=None, description="状态(0正常 1停用)")
    data_scope: Optional[int] = Field(default=None, description="数据范围")
    data_scope_dept_ids: Optional[list[int]] = Field(default=None, description="自定义数据权限部门ID")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")


class RoleUpdateMenusApis(BaseModel):
    id: int
    menu_ids: list[int] = []
    api_infos: list[dict] = []
