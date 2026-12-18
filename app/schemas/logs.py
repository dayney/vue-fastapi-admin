from datetime import datetime
from typing import Annotated, Any, Optional

from pydantic import BaseModel, BeforeValidator, Field

from app.models.enums import ErrorProcessStatus


def empty_str_to_none(value: Any) -> Any:
    """将查询参数中的空字符串转换为 None，兼容前端未传过滤项时发送空串。"""
    if value == "":
        return None
    return value


OptionalDatetimeQuery = Annotated[Optional[datetime], BeforeValidator(empty_str_to_none)]


class ErrorLogProcessIn(BaseModel):
    """异常日志处理请求体。"""

    id: int = Field(..., ge=1, description="异常日志ID")
    process_status: ErrorProcessStatus = Field(..., description="处理状态(1已处理 2已忽略)")
