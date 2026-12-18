import json
import math
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import ConfigValueType


def validate_and_parse_config_value(value: str, value_type: ConfigValueType | str) -> Any:
    """按参数值类型严格校验并转换为对应 Python 类型，非法值立即抛出 ValueError。"""
    resolved_type = ConfigValueType(value_type)

    if resolved_type == ConfigValueType.STRING:
        return value

    if resolved_type == ConfigValueType.NUMBER:
        stripped = value.strip()
        if not stripped:
            raise ValueError("number 类型参数值不能为空")
        try:
            if "." not in stripped and "e" not in stripped.lower():
                return int(stripped)
            num = float(stripped)
        except ValueError as exc:
            raise ValueError(f"参数值 '{value}' 不是合法的 number 类型") from exc
        if not math.isfinite(num):
            raise ValueError(f"参数值 '{value}' 必须是有限数字")
        return num

    if resolved_type == ConfigValueType.BOOLEAN:
        normalized = value.strip().lower()
        if normalized in ("true", "1"):
            return True
        if normalized in ("false", "0"):
            return False
        raise ValueError(f"参数值 '{value}' 不是合法的 boolean 类型（仅支持 true/false/1/0）")

    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"参数值不是合法的 JSON 格式: {exc.msg}") from exc


class ConfigCreate(BaseModel):
    """系统参数创建契约。"""

    category: str = Field("sys", min_length=1, max_length=50, description="配置分类")
    type: Literal["builtin", "custom"] = Field("custom", description="参数类型(builtin/custom)")
    name: str = Field(..., min_length=1, max_length=100, description="参数名称")
    config_key: str = Field(..., min_length=1, max_length=100, description="参数键名")
    value: str = Field("", description="参数键值")
    value_type: ConfigValueType = Field(ConfigValueType.STRING, description="值类型(string/number/boolean/json)")
    is_public: bool = Field(False, description="是否公开(免鉴权)")
    visible: bool = Field(True, description="是否在列表中可见")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("category", "name", "config_key")
    @classmethod
    def _strip_required_str(cls, val: str) -> str:
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned

    @model_validator(mode="after")
    def _check_value_type_format(self) -> "ConfigCreate":
        validate_and_parse_config_value(self.value, self.value_type)
        return self


class ConfigUpdate(BaseModel):
    """系统参数更新契约。"""

    id: int = Field(..., description="参数主键 ID")
    category: Optional[str] = Field(default=None, min_length=1, max_length=50, description="配置分类")
    type: Optional[Literal["builtin", "custom"]] = Field(default=None, description="参数类型(builtin/custom)")
    name: Optional[str] = Field(default=None, min_length=1, max_length=100, description="参数名称")
    config_key: Optional[str] = Field(default=None, min_length=1, max_length=100, description="参数键名")
    value: Optional[str] = Field(default=None, description="参数键值")
    value_type: Optional[ConfigValueType] = Field(default=None, description="值类型(string/number/boolean/json)")
    is_public: Optional[bool] = Field(default=None, description="是否公开(免鉴权)")
    visible: Optional[bool] = Field(default=None, description="是否在列表中可见")
    remark: Optional[str] = Field(default=None, max_length=500, description="备注")

    @field_validator("category", "name", "config_key")
    @classmethod
    def _strip_optional_str(cls, val: Optional[str]) -> Optional[str]:
        if val is None:
            return None
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned
