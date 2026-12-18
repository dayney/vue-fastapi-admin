from datetime import datetime, timezone
from typing import Literal

import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.models.admin import Api, Menu, Role, User
from app.models.enums import CommonStatus
from app.models.security import UserSession
from app.utils.jwt_utils import decode_token


class AuthControl:
    """认证控制依赖，负责解析与校验 JWT、token_version 及会话有效性。"""

    @classmethod
    async def verify_session(cls, session: AsyncSession, decode_data: dict) -> None:
        """预留会话校验钩子：当 Token 携带 session_id 时校验服务端会话未吊销且未过期。"""
        session_id = decode_data.get("session_id")
        if not session_id:
            return
        user_session = await session.scalar(select(UserSession).where(UserSession.session_id == session_id))
        now = datetime.now(timezone.utc)
        if user_session is None or user_session.revoked_at is not None or user_session.expires_at <= now:
            raise HTTPException(status_code=401, detail="会话已失效，请重新登录")

    @classmethod
    async def verify_token_user(
        cls,
        session: AsyncSession,
        token: str,
        expected_type: Literal["access", "refresh"],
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

            await cls.verify_session(session, decode_data)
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
        user = await cls.verify_token_user(session, token, expected_type="access")
        CTX_USER_ID.set(int(user.id))
        return user


class PermissionControl:
    """基于角色的后端接口权限校验依赖（支持免权限接口、role_api 及 menu_api）。"""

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

        # 若接口标记为 is_public=True（仅需登录免角色授权），直接放行
        public_api_id = await session.scalar(
            select(Api.id).where(Api.method == method, Api.path == path, Api.is_public.is_(True)).limit(1)
        )
        if public_api_id is not None:
            return

        stmt = (
            select(User)
            .options(
                selectinload(User.roles).selectinload(Role.apis),
                selectinload(User.roles).selectinload(Role.menus).selectinload(Menu.apis),
            )
            .where(User.id == current_user.id, User.deleted_at.is_(None))
        )
        user = await session.scalar(stmt)
        active_roles = (
            [role for role in user.roles if role.deleted_at is None and role.status == CommonStatus.NORMAL.value]
            if user
            else []
        )
        if not active_roles:
            raise HTTPException(status_code=403, detail="The user is not bound to a role")

        permission_apis: set[tuple[str, str]] = set()
        for role in active_roles:
            for api in role.apis:
                permission_apis.add((api.method, api.path))
            for menu in role.menus:
                if menu.status == CommonStatus.NORMAL.value:
                    for api in menu.apis:
                        permission_apis.add((api.method, api.path))

        if (method, path) not in permission_apis:
            raise HTTPException(status_code=403, detail=f"Permission denied method:{method} path:{path}")


DependAuth = Depends(AuthControl.is_authed)
DependPermission = Depends(PermissionControl.has_permission)
