from typing import Optional

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.session import session_controller
from app.core.database import get_session
from app.schemas.base import Success, SuccessExtra
from app.schemas.security import ForceLogoutIn
from app.utils.jwt_utils import decode_token

router = APIRouter()


def _extract_current_session_id(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    try:
        decode_data = decode_token(token, expected_type="access")
    except Exception:
        return None
    session_id = decode_data.get("session_id")
    return str(session_id) if session_id else None


@router.get("/list", summary="查看在线用户列表")
async def list_online_users(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    username: str = Query("", description="用户名关键字"),
    ip: str = Query("", description="登录IP关键字"),
    token: Optional[str] = Header(default=None, description="访问令牌"),
    session: AsyncSession = Depends(get_session),
):
    """分页查询当前未过期且未吊销的在线会话，联查用户名与所属部门。"""
    current_session_id = _extract_current_session_id(token)
    total, data = await session_controller.list_online_sessions(
        session,
        page=page,
        page_size=page_size,
        username=username,
        ip=ip,
        current_session_id=current_session_id,
    )
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.post("/force_logout", summary="强退在线用户")
async def force_logout_user(
    req_in: ForceLogoutIn,
    token: Optional[str] = Header(default=None, description="访问令牌"),
    session: AsyncSession = Depends(get_session),
):
    """按 session_id 强退指定在线会话，并记录强退登录日志与操作日志。"""
    current_session_id = _extract_current_session_id(token)
    await session_controller.force_logout(
        session,
        session_id=req_in.session_id,
        current_session_id=current_session_id,
    )
    await session.commit()
    return Success(msg="已强制下线该会话")
