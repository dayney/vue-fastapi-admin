from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt

from app.schemas.login import JWTPayload
from app.settings.config import settings


def create_access_token(*, data: JWTPayload) -> str:
    payload = data.model_dump().copy()
    encoded_jwt = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def issue_user_token(
    *,
    user,
    token_type: Literal["access", "refresh"],
    session_id: str | None = None,
) -> str:
    """按令牌类型签发对应有效期的 JWT（携带 token_version 与可选 session_id）。"""
    expire_minutes_map: dict[Literal["access", "refresh"], int] = {
        "access": settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        "refresh": settings.JWT_REFRESH_TOKEN_EXPIRE_MINUTES,
    }
    expire = datetime.now(timezone.utc) + timedelta(minutes=expire_minutes_map[token_type])
    payload = JWTPayload(
        user_id=user.id,
        username=user.username,
        is_superuser=user.is_superuser,
        token_type=token_type,
        exp=expire,
        token_version=getattr(user, "token_version", 1),
        session_id=session_id,
    )
    return create_access_token(data=payload)


def decode_token(token: str, expected_type: Literal["access", "refresh"]) -> dict:
    """解码并校验 JWT 签名、有效期与令牌类型。"""
    decode_data = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if decode_data.get("token_type") != expected_type:
        raise jwt.InvalidTokenError("Token type mismatch")
    return decode_data
