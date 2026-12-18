from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CredentialsSchema(BaseModel):
    username: str = Field(..., description="用户名称", examples=["admin"])
    password: str = Field(..., description="密码", examples=["Admin@123456"])


class JWTOut(BaseModel):
    access_token: str
    refresh_token: str
    username: str


class RefreshTokenSchema(BaseModel):
    refresh_token: str = Field(..., min_length=1, description="刷新令牌")


class AccessTokenOut(BaseModel):
    access_token: str


class JWTPayload(BaseModel):
    user_id: int
    username: str
    is_superuser: bool
    token_type: Literal["access", "refresh"]
    exp: datetime
    token_version: int | None = None
    session_id: str | None = None
