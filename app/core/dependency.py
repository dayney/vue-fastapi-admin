from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ctx import CTX_USER_ID
from app.core.data_scope import get_user_effective_apis
from app.core.database import get_session
from app.models.admin import User
from app.models.enums import CommonStatus
from app.models.security import UserSession
from app.utils.jwt_utils import decode_token


class AuthControl:
    """认证控制依赖，负责解析与校验 JWT、token_version 及会话有效性。"""

    @classmethod
    async def verify_session(
        cls,
        session: AsyncSession,
        decode_data: dict,
        *,
        touch: bool = False,
    ) -> None:
        """当 Token 携带 session_id 时校验服务端会话未吊销、未过期且未闲置超时，并按需刷新活跃时间。"""
        session_id = decode_data.get("session_id")
        if not session_id:
            return
        user_session = await session.scalar(select(UserSession).where(UserSession.session_id == str(session_id)))
        now = datetime.now(timezone.utc)
        if user_session is None or user_session.revoked_at is not None or user_session.expires_at <= now:
            raise HTTPException(status_code=401, detail="会话已失效，请重新登录")

        from app.controllers.session import get_security_config

        idle_minutes = int(await get_security_config(session, "security.session_idle_minutes"))
        if (
            idle_minutes > 0
            and user_session.last_active_at is not None
            and (now - user_session.last_active_at) > timedelta(minutes=idle_minutes)
        ):
            user_session.revoked_at = now
            await session.commit()
            raise HTTPException(status_code=401, detail="会话已超时，请重新登录")

        if touch:
            user_session.last_active_at = now
            await session.commit()

    @classmethod
    async def verify_token_user(
        cls,
        session: AsyncSession,
        token: str,
        expected_type: Literal["access", "refresh"],
        *,
        touch: bool = False,
    ) -> User:
        """校验指定类型的 JWT 并返回有效且处于启用状态的用户。"""
        try:
            decode_data = decode_token(token, expected_type=expected_type)
            user_id = decode_data.get("user_id")
            user = await session.scalar(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
            if not user or user.status != CommonStatus.NORMAL.value:
                raise HTTPException(status_code=401, detail="Authentication failed")
            if user.expire_at is not None and user.expire_at <= datetime.now(timezone.utc):
                raise HTTPException(status_code=401, detail="账号已过期")

            token_version = decode_data.get("token_version")
            if token_version is not None and int(token_version) != int(user.token_version):
                raise HTTPException(status_code=401, detail="登录凭证已失效，请重新登录")

            await cls.verify_session(session, decode_data, touch=touch)
            return user
        except HTTPException:
            raise
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=401, detail="登录已过期")
        except jwt.InvalidTokenError:
            raise HTTPException(status_code=401, detail="无效的Token")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"{repr(e)}")

    @classmethod
    async def is_authed(
        cls,
        token: str = Header(..., description="token验证"),
        session: AsyncSession = Depends(get_session),
    ) -> User:
        """校验请求头中的访问令牌，并写入请求上下文用户 ID。"""
        user = await cls.verify_token_user(session, token, expected_type="access", touch=True)
        CTX_USER_ID.set(int(user.id))
        return user


class PermissionControl:
    """基于角色的后端接口权限校验依赖（支持免权限接口、role_api 及 menu_api，带进程内权限缓存）。"""

    @classmethod
    async def has_permission(
        cls,
        request: Request,
        current_user: User = Depends(AuthControl.is_authed),
        session: AsyncSession = Depends(get_session),
    ) -> None:
        """校验当前用户是否具备访问目标方法与路径的接口权限。"""
        if current_user.is_superuser:
            return

        method = request.method
        path = request.url.path
        route = request.scope.get("route")
        route_path = getattr(route, "path_format", None)

        effective_apis = await get_user_effective_apis(session, current_user.id)
        if (method, path) in effective_apis or (route_path and (method, route_path) in effective_apis):
            return

        raise HTTPException(status_code=403, detail=f"Permission denied method:{method} path:{path}")


DependAuth = Depends(AuthControl.is_authed)
DependPermission = Depends(PermissionControl.has_permission)
