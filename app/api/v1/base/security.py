from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.log import login_log_controller
from app.controllers.session import (
    get_security_config,
    record_login_log,
    revoke_session,
    revoke_session_by_refresh_token,
    revoke_user_sessions,
    validate_password_policy,
)
from app.controllers.user import user_controller
from app.core.captcha import create_captcha
from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import DependAuth
from app.core.exceptions import NotFoundError
from app.core.operate_log import record_operate_log
from app.core.rate_limit import rate_limit
from app.models.base import orm_to_dict
from app.models.enums import LoginResult, LoginType, OperateType
from app.models.log import LoginLog
from app.models.security import UserSession
from app.schemas.base import Fail, Success, SuccessExtra
from app.schemas.security import CaptchaOut, ForceChangePasswordIn, KickMySessionIn, LogoutIn
from app.settings.config import settings
from app.utils.jwt_utils import decode_token
from app.utils.password import verify_password

router = APIRouter()


def _extract_current_session_id(token: Optional[str]) -> Optional[str]:
    """从请求头访问令牌中提取可选 session_id。"""
    if not token:
        return None
    decode_data = decode_token(token, expected_type="access")
    session_id = decode_data.get("session_id")
    return str(session_id) if session_id else None


@router.get(
    "/captcha",
    summary="获取图形验证码",
    dependencies=[rate_limit("captcha", limit=30, window_seconds=60)],
)
async def get_login_captcha(session: AsyncSession = Depends(get_session)):
    """免鉴权获取 4 位 SVG 图形验证码（受限流保护）。"""
    enabled = bool(await get_security_config(session, "security.captcha_enabled"))
    if not enabled:
        payload = CaptchaOut(enabled=False, captcha_id="", svg="")
        return Success(data=payload.model_dump())

    captcha_id, svg_uri = await create_captcha(session)
    await session.commit()
    payload = CaptchaOut(enabled=True, captcha_id=captcha_id, svg=svg_uri)
    return Success(data=payload.model_dump())


@router.post("/logout", summary="退出登录", dependencies=[DependAuth])
async def logout(
    token: str = Header(..., description="访问令牌"),
    req_in: Optional[LogoutIn] = Body(default=None),
    session: AsyncSession = Depends(get_session),
):
    """吊销当前服务端会话或刷新令牌，并写入登出日志。"""
    user_id = CTX_USER_ID.get()
    decode_data = decode_token(token, expected_type="access")
    session_id = decode_data.get("session_id")
    username = str(decode_data.get("username") or "")

    revoked = False
    if session_id:
        existing_session = await session.scalar(select(UserSession).where(UserSession.session_id == str(session_id)))
        if existing_session is not None:
            await revoke_session(session, session_id=str(session_id), log_type=LoginType.LOGOUT)
            revoked = True

    if not revoked and req_in and req_in.refresh_token:
        matched = await revoke_session_by_refresh_token(
            session,
            refresh_token=req_in.refresh_token,
            log_type=LoginType.LOGOUT,
        )
        revoked = matched is not None

    if not revoked:
        await record_login_log(
            session,
            log_type=LoginType.LOGOUT,
            user_id=user_id,
            username=username,
            result=LoginResult.SUCCESS,
        )

    await session.commit()
    return Success(msg="已退出登录")


@router.get("/my_sessions", summary="查看我的在线设备", dependencies=[DependAuth])
async def get_my_sessions(
    token: str = Header(..., description="访问令牌"),
    session: AsyncSession = Depends(get_session),
):
    """查看当前登录用户所有未过期且未吊销的活跃会话，并标记当前设备。"""
    user_id = CTX_USER_ID.get()
    current_session_id = _extract_current_session_id(token)
    now = datetime.now(timezone.utc)

    rows = (
        await session.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .order_by(UserSession.last_active_at.desc(), UserSession.id.desc())
        )
    ).all()

    data = [
        {
            "id": item.id,
            "session_id": item.session_id,
            "ip": item.ip,
            "user_agent": item.user_agent,
            "last_active_at": item.last_active_at.strftime(settings.DATETIME_FORMAT),
            "expires_at": item.expires_at.strftime(settings.DATETIME_FORMAT),
            "created_at": item.created_at.strftime(settings.DATETIME_FORMAT),
            "is_current": bool(current_session_id and item.session_id == current_session_id),
        }
        for item in rows
    ]
    return Success(data=data)


@router.post("/kick_my_session", summary="下线我的其他会话", dependencies=[DependAuth])
async def kick_my_session(
    req_in: KickMySessionIn,
    token: str = Header(..., description="访问令牌"),
    session: AsyncSession = Depends(get_session),
):
    """下线当前用户名下的其他在线会话（不可用于当前正在使用的会话）。"""
    user_id = CTX_USER_ID.get()
    current_session_id = _extract_current_session_id(token)
    if current_session_id and req_in.session_id == current_session_id:
        raise HTTPException(status_code=400, detail="不能下线当前正在使用的会话，请使用退出登录")

    target_session = await session.scalar(
        select(UserSession).where(
            UserSession.session_id == req_in.session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
    )
    if target_session is None:
        raise NotFoundError(f"会话(session_id={req_in.session_id})不存在或已下线")

    await revoke_session(session, session_id=target_session.session_id, log_type=LoginType.FORCE_LOGOUT)
    await session.commit()
    return Success(msg="已下线该设备会话")


@router.get("/my_login_logs", summary="查看我的登录记录", dependencies=[DependAuth])
async def get_my_login_logs(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    session: AsyncSession = Depends(get_session),
):
    """分页查看当前用户本人的最近登录记录。"""
    user_id = CTX_USER_ID.get()
    total, items = await login_log_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=[LoginLog.user_id == user_id],
        order_by=[LoginLog.created_at.desc(), LoginLog.id.desc()],
    )
    data = [orm_to_dict(item) for item in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.post("/force_change_password", summary="按安全策略强制修改密码", dependencies=[DependAuth])
async def force_change_password(
    req_in: ForceChangePasswordIn,
    token: str = Header(..., description="访问令牌"),
    session: AsyncSession = Depends(get_session),
):
    """校验旧密码及密码复杂度/历史策略，修改密码并使其他端会话失效。"""
    user_id = CTX_USER_ID.get()
    current_session_id = _extract_current_session_id(token)
    user = await user_controller.get(session, user_id)

    if not user.password or not verify_password(req_in.old_password, user.password):
        return Fail(code=400, msg="旧密码验证错误！")

    new_hash = await validate_password_policy(session, user, req_in.new_password, record_history=True)
    user.password = new_hash
    user.must_change_password = False
    user.password_updated_at = datetime.now(timezone.utc)
    user.token_version = (user.token_version or 1) + 1
    await session.flush()

    await revoke_user_sessions(session, user_id=user.id, exclude_session_id=current_session_id)
    await record_operate_log(
        session,
        type="security",
        sub_type=OperateType.UPDATE,
        biz_id=user.id,
        action=f"用户 {user.username} 修改登录密码并刷新安全凭证",
        user_id=user.id,
        username=user.username,
    )
    await session.commit()
    return Success(msg="密码修改成功")
