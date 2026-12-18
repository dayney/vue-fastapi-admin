from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.models.enums import CommonStatus


def _validate_status(val: Optional[int]) -> Optional[int]:
    if val is None:
        return None
    if val not in (CommonStatus.NORMAL.value, CommonStatus.DISABLED.value):
        raise ValueError("status 仅支持 0(正常) 或 1(停用)")
    return val


class DictTypeCreate(BaseModel):
    """数据字典类型创建契约。"""

    name: str = Field(..., min_length=1, max_length=100, description="字典名称")
    type: str = Field(..., min_length=1, max_length=100, description="字典类型编码")
    status: int = Field(CommonStatus.NORMAL.value, description="状态(0正常 1停用)")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("name", "type")
    @classmethod
    def _strip_required(cls, val: str) -> str:
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned

    @field_validator("status")
    @classmethod
    def _check_status(cls, val: int) -> int:
        res = _validate_status(val)
        assert res is not None
        return res


class DictTypeUpdate(BaseModel):
    """数据字典类型更新契约。"""

    id: int = Field(..., description="字典类型主键 ID")
    name: Optional[str] = Field(default=None, min_length=1, max_length=100, description="字典名称")
    type: Optional[str] = Field(default=None, min_length=1, max_length=100, description="字典类型编码")
    status: Optional[int] = Field(default=None, description="状态(0正常 1停用)")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("name", "type")
    @classmethod
    def _strip_optional(cls, val: Optional[str]) -> Optional[str]:
        if val is None:
            return None
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned

    @field_validator("status")
    @classmethod
    def _check_status(cls, val: Optional[int]) -> Optional[int]:
        return _validate_status(val)


class DictDataCreate(BaseModel):
    """数据字典项创建契约。"""

    dict_type: str = Field(..., min_length=1, max_length=100, description="字典类型编码")
    label: str = Field(..., min_length=1, max_length=100, description="字典标签")
    value: str = Field(..., min_length=1, max_length=100, description="字典键值")
    sort: int = Field(0, description="排序")
    status: int = Field(CommonStatus.NORMAL.value, description="状态(0正常 1停用)")
    color_type: Optional[str] = Field(default=None, max_length=32, description="颜色类型")
    css_class: Optional[str] = Field(default=None, max_length=100, description="样式属性")
    label_i18n: Optional[dict[str, str]] = Field(default=None, description="国际化标签")
    is_default: bool = Field(False, description="是否默认选中")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("dict_type", "label", "value")
    @classmethod
    def _strip_required(cls, val: str) -> str:
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned

    @field_validator("status")
    @classmethod
    def _check_status(cls, val: int) -> int:
        res = _validate_status(val)
        assert res is not None
        return res


class DictDataUpdate(BaseModel):
    """数据字典项更新契约。"""

    id: int = Field(..., description="字典项主键 ID")
    dict_type: Optional[str] = Field(default=None, min_length=1, max_length=100, description="字典类型编码")
    label: Optional[str] = Field(default=None, min_length=1, max_length=100, description="字典标签")
    value: Optional[str] = Field(default=None, min_length=1, max_length=100, description="字典键值")
    sort: Optional[int] = Field(default=None, description="排序")
    status: Optional[int] = Field(default=None, description="状态(0正常 1停用)")
    color_type: Optional[str] = Field(default=None, max_length=32, description="颜色类型")
    css_class: Optional[str] = Field(default=None, max_length=100, description="样式属性")
    label_i18n: Optional[dict[str, str]] = Field(default=None, description="国际化标签")
    is_default: Optional[bool] = Field(default=None, description="是否默认选中")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("dict_type", "label", "value")
    @classmethod
    def _strip_optional(cls, val: Optional[str]) -> Optional[str]:
        if val is None:
            return None
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned

    @field_validator("status")
    @classmethod
    def _check_status(cls, val: Optional[int]) -> Optional[int]:
        return _validate_status(val)
