from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import CommonStatus, UserSex


def _normalize_dept_id(value: Any) -> Optional[int]:
    """将 0 或空值归一化为 None，满足 User.dept_id 外键约束。"""
    if value is None or value == 0 or value == "":
        return None
    return int(value)


class BaseUser(BaseModel):
    id: int
    email: Optional[EmailStr] = None
    username: Optional[str] = None
    alias: Optional[str] = None
    nickname: Optional[str] = None
    phone: Optional[str] = None
    sex: int = UserSex.UNKNOWN.value
    avatar_file_id: Optional[int] = None
    status: int = CommonStatus.NORMAL.value
    is_superuser: Optional[bool] = False
    must_change_password: bool = False
    expire_at: Optional[datetime] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    roles: Optional[list] = []


class UserCreate(BaseModel):
    email: EmailStr = Field(examples=["admin@qq.com"])
    username: str = Field(examples=["admin"])
    password: str = Field(examples=["Admin@123456"])
    alias: Optional[str] = Field(default=None, max_length=30, description="姓名")
    nickname: Optional[str] = Field(default=None, max_length=50, description="用户昵称")
    phone: Optional[str] = Field(default=None, max_length=20, description="电话")
    sex: int = Field(default=UserSex.UNKNOWN.value, description="性别")
    status: int = Field(default=CommonStatus.NORMAL.value, description="状态(0正常 1停用)")
    is_superuser: Optional[bool] = False
    role_ids: Optional[List[int]] = []
    post_ids: Optional[List[int]] = []
    dept_id: Optional[int] = Field(default=None, description="部门ID")
    expire_at: Optional[datetime] = Field(default=None, description="账号有效期")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("dept_id", mode="before")
    @classmethod
    def _clean_dept_id(cls, value: Any) -> Optional[int]:
        return _normalize_dept_id(value)

    def create_dict(self):
        return self.model_dump(exclude_unset=True, exclude={"role_ids", "post_ids"})


class UserUpdate(BaseModel):
    id: int
    email: Optional[EmailStr] = None
    username: Optional[str] = None
    alias: Optional[str] = Field(default=None, max_length=30)
    nickname: Optional[str] = Field(default=None, max_length=50)
    phone: Optional[str] = Field(default=None, max_length=20)
    sex: Optional[int] = None
    avatar_file_id: Optional[int] = None
    status: Optional[int] = None
    is_superuser: Optional[bool] = None
    role_ids: Optional[List[int]] = None
    post_ids: Optional[List[int]] = None
    dept_id: Optional[int] = None
    expire_at: Optional[datetime] = None
    remark: Optional[str] = Field(default=None, max_length=500)

    @field_validator("dept_id", mode="before")
    @classmethod
    def _clean_dept_id(cls, value: Any) -> Optional[int]:
        return _normalize_dept_id(value)


class ResetPasswordIn(BaseModel):
    user_id: int = Field(..., description="用户ID")
    new_password: Optional[str] = Field(default=None, description="新密码，为空则自动生成12位随机强密码")


class UpdatePassword(BaseModel):
    old_password: str = Field(description="旧密码")
    new_password: str = Field(description="新密码")
