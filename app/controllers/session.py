import hashlib
import ipaddress
import json
import math
import string
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.core.ctx import CTX_CLIENT_IP, CTX_TRACE_ID, CTX_USER_AGENT, CTX_USER_ID
from app.core.dependency import AuthControl
from app.core.exceptions import NotFoundError
from app.core.operate_log import record_operate_log
from app.models.admin import Dept, User
from app.models.config import SysConfig
from app.models.enums import ConfigValueType, LoginResult, LoginType, OperateType
from app.models.log import LoginLog
from app.models.security import LoginAttempt, PasswordHistory, UserSession
from app.settings.config import settings
from app.utils.password import get_password_hash, verify_password

_SPECIAL_CHARS = set(string.punctuation)


async def get_security_config(session: AsyncSession, config_key: str) -> Any:
    """Fail-Fast 读取 SysConfig 并按 value_type 强类型转换；缺失或格式非法直接报错。"""
    cfg = await session.scalar(select(SysConfig).where(SysConfig.config_key == config_key))
    if cfg is None:
        raise NotFoundError(f"系统参数 {config_key} 未配置")

    raw = cfg.value
    value_type = cfg.value_type
    if value_type == ConfigValueType.BOOLEAN.value:
        lowered = raw.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
        raise ValueError(f"系统参数 {config_key} 布尔值非法: {raw!r}")
    if value_type == ConfigValueType.NUMBER.value:
        stripped = raw.strip()
        try:
            return int(stripped)
        except ValueError:
            return float(stripped)
    if value_type == ConfigValueType.JSON.value:
        return json.loads(raw)
    return raw


def hash_refresh_token(refresh_token: str) -> str:
    """对刷新令牌进行 SHA-256 摘要，避免明文落库。"""
    return hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()


async def validate_password_policy(
    session: AsyncSession,
    user: User | None,
    new_password: str,
    *,
    record_history: bool = True,
) -> str:
    """
    校验密码最小长度、复杂度与历史密码不可复用策略，返回新密码 Argon2 哈希；
    当 user 存在且 record_history=True 时同步记录 PasswordHistory。
    """
    min_length = int(await get_security_config(session, "security.password_min_length"))
    require_complexity = bool(await get_security_config(session, "security.password_require_complexity"))
    history_count = int(await get_security_config(session, "security.password_history_count"))

    if len(new_password) < min_length:
        raise HTTPException(status_code=400, detail=f"密码长度不能少于 {min_length} 位")

    if require_complexity:
        has_upper = any(ch.isupper() for ch in new_password)
        has_lower = any(ch.islower() for ch in new_password)
        has_digit = any(ch.isdigit() for ch in new_password)
        has_symbol = any(ch in _SPECIAL_CHARS for ch in new_password)
        if not (has_upper and has_lower and has_digit and has_symbol):
            raise HTTPException(status_code=400, detail="密码必须包含大写字母、小写字母、数字和特殊符号")

    if user is not None and history_count > 0:
        recent_hashes = list(
            (
                await session.scalars(
                    select(PasswordHistory.password_hash)
                    .where(PasswordHistory.user_id == user.id)
                    .order_by(PasswordHistory.created_at.desc(), PasswordHistory.id.desc())
                    .limit(history_count)
                )
            ).all()
        )
        for old_hash in recent_hashes:
            if verify_password(new_password, old_hash):
                raise HTTPException(status_code=400, detail=f"新密码不能与最近 {history_count} 次历史密码相同")
        # 种子用户首次改密时 PasswordHistory 可能尚未入库当前密码，顺带校验当前密码防即刻复用
        if user.password and user.password not in recent_hashes and verify_password(new_password, user.password):
            raise HTTPException(status_code=400, detail=f"新密码不能与最近 {history_count} 次历史密码相同")

    new_hash = get_password_hash(new_password)
    if user is not None and record_history:
        session.add(PasswordHistory(user_id=user.id, password_hash=new_hash))
        await session.flush()
    return new_hash


async def check_maintenance_mode(session: AsyncSession, user: User | None) -> None:
    """维护模式开启时拦截非超级管理员登录。"""
    maintenance_mode = bool(await get_security_config(session, "site.maintenance_mode"))
    if maintenance_mode and (user is None or not user.is_superuser):
        raise HTTPException(status_code=503, detail="系统正在维护中，仅超级管理员可登录")


def _ip_matches_rules(client_ip: str, rules: list[str]) -> bool:
    """判断客户端 IP 是否命中单 IP 或 CIDR 网段规则列表；非标准 IP 字符串安全回退为精确匹配。"""
    normalized_ip = client_ip.strip()
    if not normalized_ip:
        return False

    try:
        parsed_ip = ipaddress.ip_address(normalized_ip)
    except ValueError:
        parsed_ip = None

    for rule in rules:
        if normalized_ip == rule:
            return True
        if parsed_ip is None:
            continue
        try:
            network = ipaddress.ip_network(rule, strict=False)
        except ValueError:
            continue
        if parsed_ip in network:
            return True
    return False


async def check_ip_access_control(session: AsyncSession, client_ip: str) -> None:
    """校验登录 IP 黑白名单策略：命中黑名单或白名单非空且未命中时拒绝登录。"""
    raw_blacklist = await get_security_config(session, "security.ip_blacklist")
    raw_whitelist = await get_security_config(session, "security.ip_whitelist")

    if not isinstance(raw_blacklist, list):
        raise ValueError("系统参数 security.ip_blacklist 必须为 JSON 数组")
    if not isinstance(raw_whitelist, list):
        raise ValueError("系统参数 security.ip_whitelist 必须为 JSON 数组")

    blacklist = [str(item).strip() for item in raw_blacklist if str(item).strip()]
    whitelist = [str(item).strip() for item in raw_whitelist if str(item).strip()]

    if blacklist and _ip_matches_rules(client_ip, blacklist):
        raise HTTPException(status_code=403, detail="当前 IP 不允许登录后台")
    if whitelist and not _ip_matches_rules(client_ip, whitelist):
        raise HTTPException(status_code=403, detail="当前 IP 不允许登录后台")


async def check_login_lock(session: AsyncSession, username: str) -> None:
    """检查账号是否处于登录失败锁定期，锁定已过期则自动清零计数。"""
    attempt = await session.scalar(select(LoginAttempt).where(LoginAttempt.username == username))
    if attempt is None or attempt.locked_until is None:
        return

    now = datetime.now(timezone.utc)
    if attempt.locked_until > now:
        remaining_minutes = max(1, math.ceil((attempt.locked_until - now).total_seconds() / 60))
        raise HTTPException(status_code=423, detail=f"账号已被锁定，请 {remaining_minutes} 分钟后再试")

    attempt.fail_count = 0
    attempt.locked_until = None
    await session.flush()


async def record_login_failure(session: AsyncSession, username: str) -> LoginAttempt:
    """累加登录失败次数并在达到阈值时锁定账号。"""
    max_fail_count = int(await get_security_config(session, "security.login_max_fail_count"))
    lock_minutes = int(await get_security_config(session, "security.login_lock_minutes"))
    now = datetime.now(timezone.utc)

    attempt = await session.scalar(select(LoginAttempt).where(LoginAttempt.username == username))
    if attempt is None:
        attempt = LoginAttempt(username=username, fail_count=0)
        session.add(attempt)

    attempt.fail_count = (attempt.fail_count or 0) + 1
    attempt.last_fail_at = now
    if max_fail_count > 0 and attempt.fail_count >= max_fail_count:
        attempt.locked_until = now + timedelta(minutes=lock_minutes)

    await session.flush()
    return attempt


async def clear_login_failures(session: AsyncSession, username: str) -> None:
    """登录成功后清空连续失败计数与锁定状态。"""
    attempt = await session.scalar(select(LoginAttempt).where(LoginAttempt.username == username))
    if attempt is None:
        return
    attempt.fail_count = 0
    attempt.locked_until = None
    await session.flush()


async def record_login_log(
    session: AsyncSession,
    *,
    log_type: LoginType | int,
    username: str,
    result: LoginResult | int,
    user_id: int | None = None,
    fail_reason: str | None = None,
    user_ip: str | None = None,
    user_agent: str | None = None,
) -> LoginLog:
    """写入登录/登出/强退日志，自动读取上下文 trace_id、IP 与 User-Agent。"""
    log_type_val = log_type.value if isinstance(log_type, LoginType) else int(log_type)
    result_val = result.value if isinstance(result, LoginResult) else int(result)
    effective_ip = (user_ip if user_ip is not None else CTX_CLIENT_IP.get())[:64]
    effective_ua = (user_agent if user_agent is not None else CTX_USER_AGENT.get())[:512]

    entry = LoginLog(
        log_type=log_type_val,
        trace_id=CTX_TRACE_ID.get()[:64],
        user_id=user_id,
        username=username[:64],
        result=result_val,
        fail_reason=fail_reason[:255] if fail_reason else None,
        user_ip=effective_ip,
        user_agent=effective_ua,
    )
    session.add(entry)
    await session.flush()
    return entry


async def create_user_session(
    session: AsyncSession,
    *,
    user: User,
    session_id: str,
    refresh_token: str,
    ip: str | None = None,
    user_agent: str | None = None,
    expires_at: datetime | None = None,
) -> UserSession:
    """创建服务端用户会话记录；若开启单端登录开关则自动吊销旧会话。"""
    now = datetime.now(timezone.utc)
    single_session = bool(await get_security_config(session, "security.single_session"))
    if single_session:
        await revoke_user_sessions(session, user_id=user.id)

    effective_ip = (ip if ip is not None else CTX_CLIENT_IP.get())[:64]
    effective_ua = (user_agent if user_agent is not None else CTX_USER_AGENT.get())[:512]
    effective_expires = expires_at or (now + timedelta(minutes=settings.JWT_REFRESH_TOKEN_EXPIRE_MINUTES))

    user_session = UserSession(
        session_id=session_id,
        user_id=user.id,
        refresh_token_hash=hash_refresh_token(refresh_token),
        ip=effective_ip,
        user_agent=effective_ua,
        last_active_at=now,
        expires_at=effective_expires,
    )
    session.add(user_session)
    await session.flush()
    return user_session


async def revoke_session(
    session: AsyncSession,
    *,
    session_id: str,
    log_type: LoginType = LoginType.LOGOUT,
) -> UserSession:
    """按 session_id 吊销指定会话并写入登录日志，不存在时抛出 NotFoundError。"""
    user_session = await session.scalar(select(UserSession).where(UserSession.session_id == session_id))
    if user_session is None:
        raise NotFoundError(f"会话(session_id={session_id})不存在")

    now = datetime.now(timezone.utc)
    if user_session.revoked_at is None:
        user_session.revoked_at = now
        await session.flush()

    target_username = await session.scalar(select(User.username).where(User.id == user_session.user_id))
    await record_login_log(
        session,
        log_type=log_type,
        user_id=user_session.user_id,
        username=target_username or "",
        result=LoginResult.SUCCESS,
    )
    return user_session


async def revoke_session_by_refresh_token(
    session: AsyncSession,
    *,
    refresh_token: str,
    log_type: LoginType = LoginType.LOGOUT,
) -> UserSession | None:
    """按 refresh_token 摘要查找并吊销未吊销的会话。"""
    token_hash = hash_refresh_token(refresh_token)
    user_session = await session.scalar(
        select(UserSession)
        .where(UserSession.refresh_token_hash == token_hash, UserSession.revoked_at.is_(None))
        .order_by(UserSession.id.desc())
        .limit(1)
    )
    if user_session is None:
        return None
    user_session.revoked_at = datetime.now(timezone.utc)
    await session.flush()

    target_username = await session.scalar(select(User.username).where(User.id == user_session.user_id))
    await record_login_log(
        session,
        log_type=log_type,
        user_id=user_session.user_id,
        username=target_username or "",
        result=LoginResult.SUCCESS,
    )
    return user_session


async def revoke_user_sessions(
    session: AsyncSession,
    *,
    user_id: int,
    exclude_session_id: str | None = None,
) -> int:
    """吊销指定用户的所有活跃会话（可选保留当前会话），返回吊销数量。"""
    stmt = select(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if exclude_session_id:
        stmt = stmt.where(UserSession.session_id != exclude_session_id)
    sessions = list((await session.scalars(stmt)).all())
    now = datetime.now(timezone.utc)
    for item in sessions:
        item.revoked_at = now
    if sessions:
        await session.flush()
    return len(sessions)


async def verify_secondary_password(
    request: Request,
    current_user: User = Depends(AuthControl.is_authed),
) -> User:
    """敏感操作二次密码校验依赖：从 Header(X-Confirm-Password) 或请求体 confirm_password 校验当前用户密码。"""
    confirm_password = request.headers.get("X-Confirm-Password") or request.headers.get("confirm_password")
    if not confirm_password:
        content_type = request.headers.get("content-type", "")
        if "application/json" in content_type.lower():
            try:
                body = await request.json()
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="请求体 JSON 格式错误") from exc
            if isinstance(body, dict):
                raw_val = body.get("confirm_password")
                if isinstance(raw_val, str):
                    confirm_password = raw_val

    if not confirm_password or not confirm_password.strip():
        raise HTTPException(status_code=400, detail="请提供当前密码进行二次确认")
    if not current_user.password or not verify_password(confirm_password, current_user.password):
        raise HTTPException(status_code=403, detail="二次密码验证失败")
    return current_user


class SessionController(CRUDBase[UserSession, BaseModel, BaseModel]):
    """用户会话与在线用户管理控制器。"""

    def __init__(self) -> None:
        super().__init__(model=UserSession)

    async def list_online_sessions(
        self,
        session: AsyncSession,
        *,
        page: int,
        page_size: int,
        username: str = "",
        ip: str = "",
        current_session_id: str | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        """分页联查当前未过期且未吊销的在线会话，附带用户名、昵称与部门名称。"""
        now = datetime.now(timezone.utc)
        filters: list[Any] = [
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
            User.deleted_at.is_(None),
        ]
        if username:
            filters.append(User.username.icontains(username))
        if ip:
            filters.append(UserSession.ip.icontains(ip))

        count_stmt = (
            select(func.count()).select_from(UserSession).join(User, User.id == UserSession.user_id).where(*filters)
        )
        total = int((await session.scalar(count_stmt)) or 0)

        stmt = (
            select(UserSession, User.username, User.nickname, Dept.name.label("dept_name"))
            .join(User, User.id == UserSession.user_id)
            .outerjoin(Dept, (Dept.id == User.dept_id) & Dept.deleted_at.is_(None))
            .where(*filters)
            .order_by(UserSession.last_active_at.desc(), UserSession.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = (await session.execute(stmt)).all()
        items = [
            {
                "id": sess.id,
                "session_id": sess.session_id,
                "user_id": sess.user_id,
                "username": uname,
                "nickname": nickname,
                "dept_name": dept_name or "",
                "ip": sess.ip,
                "user_agent": sess.user_agent,
                "last_active_at": sess.last_active_at.strftime(settings.DATETIME_FORMAT),
                "expires_at": sess.expires_at.strftime(settings.DATETIME_FORMAT),
                "created_at": sess.created_at.strftime(settings.DATETIME_FORMAT),
                "is_current": bool(current_session_id and sess.session_id == current_session_id),
            }
            for sess, uname, nickname, dept_name in rows
        ]
        return total, items

    async def force_logout(
        self,
        session: AsyncSession,
        *,
        session_id: str,
        current_session_id: str | None = None,
    ) -> UserSession:
        """管理员强退指定会话，禁止强退当前操作者正在使用的会话并记录登录日志与操作日志。"""
        if current_session_id and session_id == current_session_id:
            raise HTTPException(status_code=400, detail="不能强退当前正在使用的会话")

        user_session = await session.scalar(
            select(UserSession).where(UserSession.session_id == session_id, UserSession.revoked_at.is_(None))
        )
        if user_session is None:
            raise NotFoundError(f"在线会话(session_id={session_id})不存在或已下线")

        user_session.revoked_at = datetime.now(timezone.utc)
        await session.flush()

        target_username = await session.scalar(select(User.username).where(User.id == user_session.user_id))
        await record_login_log(
            session,
            log_type=LoginType.FORCE_LOGOUT,
            user_id=user_session.user_id,
            username=target_username or "",
            result=LoginResult.SUCCESS,
            user_ip=user_session.ip,
            user_agent=user_session.user_agent,
        )
        await record_operate_log(
            session,
            type="online",
            sub_type=OperateType.FORCE_LOGOUT,
            biz_id=session_id,
            action=f"强退用户 {target_username or user_session.user_id} 会话 {session_id}",
            extra={
                "target_user_id": user_session.user_id,
                "target_username": target_username,
                "session_id": session_id,
            },
            user_id=CTX_USER_ID.get() or None,
        )
        return user_session


session_controller = SessionController()
