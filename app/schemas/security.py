from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CaptchaOut(BaseModel):
    """图形验证码接口响应模型。"""

    enabled: bool = Field(..., description="是否启用图形验证码")
    captcha_id: str = Field("", description="验证码ID")
    svg: str = Field("", description="SVG 验证码 Data URI")


class LogoutIn(BaseModel):
    """登出请求体（可选传入 refresh_token 一并吊销）。"""

    refresh_token: Optional[str] = Field(default=None, description="可选刷新令牌")


class KickMySessionIn(BaseModel):
    """个人下线其他会话请求体。"""

    session_id: str = Field(..., min_length=1, max_length=64, description="目标会话ID")


class ForceLogoutIn(BaseModel):
    """管理员强退在线会话请求体。"""

    session_id: str = Field(..., min_length=1, max_length=64, description="目标会话ID")


class ForceChangePasswordIn(BaseModel):
    """强制改密请求体（遵循密码策略与历史密码校验）。"""

    old_password: str = Field(..., min_length=1, description="当前密码")
    new_password: str = Field(..., min_length=1, description="新密码")


class UserSessionItem(BaseModel):
    """在线会话列表项模型。"""

    id: int
    session_id: str
    user_id: int
    username: str
    nickname: Optional[str] = None
    dept_name: str = ""
    ip: str
    user_agent: str
    last_active_at: datetime
    expires_at: datetime
    created_at: datetime
    is_current: bool = False
