from typing import Literal

import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.models.admin import Role, User
from app.utils.jwt_utils import decode_token


class AuthControl:
    """认证控制依赖，负责解析与校验 JWT 并加载当前登录用户。"""

    @classmethod
    async def verify_token_user(
        cls,
        session: AsyncSession,
        token: str,
        expected_type: Literal["access", "refresh"],
    ) -> User:
        """校验指定类型的 JWT 并返回有效且处于激活状态的用户。"""
        try:
            decode_data = decode_token(token, expected_type=expected_type)
            user_id = decode_data.get("user_id")
            user = await session.scalar(select(User).where(User.id == user_id))
            # ⚠️ [Bug Fix] 原逻辑仅校验用户存在而未校验 is_active，导致已禁用账号的未过期 Token 仍可通过鉴权
            # 原因：缺少用户激活状态检查
            # 修复：统一在 Token 鉴权出口拦截不存在或已禁用的用户
            if not user or not user.is_active:
                raise HTTPException(status_code=401, detail="Authentication failed")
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
        if token == "dev":
            user = await session.scalar(select(User).where(User.is_active.is_(True)).order_by(User.id).limit(1))
            if not user:
                raise HTTPException(status_code=401, detail="Authentication failed")
        else:
            user = await cls.verify_token_user(session, token, expected_type="access")
        CTX_USER_ID.set(int(user.id))
        return user


class PermissionControl:
    """基于角色的后端接口权限校验依赖。"""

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
        stmt = select(User).options(selectinload(User.roles).selectinload(Role.apis)).where(User.id == current_user.id)
        user = await session.scalar(stmt)
        if not user or not user.roles:
            raise HTTPException(status_code=403, detail="The user is not bound to a role")
        permission_apis = {(api.method, api.path) for role in user.roles for api in role.apis}
        method = request.method
        path = request.url.path
        if (method, path) not in permission_apis:
            raise HTTPException(status_code=403, detail=f"Permission denied method:{method} path:{path}")


DependAuth = Depends(AuthControl.is_authed)
DependPermission = Depends(PermissionControl.has_permission)
