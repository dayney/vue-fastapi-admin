from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CommonStatus


def _strip_required_str(value: Any, field_label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_label}必须为字符串")
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_label}不能为空")
    return stripped


def _validate_common_status(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("状态值无效")
    status_val = int(value)
    if status_val not in (CommonStatus.NORMAL.value, CommonStatus.DISABLED.value):
        raise ValueError("状态必须为 0(正常) 或 1(停用)")
    return status_val


class BasePost(BaseModel):
    """岗位信息出参模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    sort: int = 0
    status: int = CommonStatus.NORMAL.value
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PostCreate(BaseModel):
    """创建岗位入参模型。"""

    code: str = Field(..., max_length=64, description="岗位编码", examples=["dev"])
    name: str = Field(..., max_length=50, description="岗位名称", examples=["研发工程师"])
    sort: int = Field(default=0, description="排序")
    status: int = Field(default=CommonStatus.NORMAL.value, description="状态(0正常 1停用)")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("code", mode="before")
    @classmethod
    def _clean_code(cls, value: Any) -> str:
        cleaned = _strip_required_str(value, "岗位编码")
        if len(cleaned) > 64:
            raise ValueError("岗位编码长度不能超过 64 个字符")
        return cleaned

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: Any) -> str:
        cleaned = _strip_required_str(value, "岗位名称")
        if len(cleaned) > 50:
            raise ValueError("岗位名称长度不能超过 50 个字符")
        return cleaned

    @field_validator("status", mode="before")
    @classmethod
    def _clean_status(cls, value: Any) -> int:
        return _validate_common_status(value)


class PostUpdate(BaseModel):
    """更新岗位入参模型。"""

    id: int = Field(..., description="岗位ID")
    code: Optional[str] = Field(default=None, max_length=64, description="岗位编码")
    name: Optional[str] = Field(default=None, max_length=50, description="岗位名称")
    sort: Optional[int] = Field(default=None, description="排序")
    status: Optional[int] = Field(default=None, description="状态(0正常 1停用)")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("code", mode="before")
    @classmethod
    def _clean_code(cls, value: Any) -> str:
        cleaned = _strip_required_str(value, "岗位编码")
        if len(cleaned) > 64:
            raise ValueError("岗位编码长度不能超过 64 个字符")
        return cleaned

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: Any) -> str:
        cleaned = _strip_required_str(value, "岗位名称")
        if len(cleaned) > 50:
            raise ValueError("岗位名称长度不能超过 50 个字符")
        return cleaned

    @field_validator("sort", mode="before")
    @classmethod
    def _reject_null_sort(cls, value: Any) -> int:
        if value is None or isinstance(value, bool):
            raise ValueError("排序必须为整数")
        return int(value)

    @field_validator("status", mode="before")
    @classmethod
    def _clean_status(cls, value: Any) -> int:
        return _validate_common_status(value)
