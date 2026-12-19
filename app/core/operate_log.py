from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ctx import CTX_AGENT_META, CTX_CLIENT_IP, CTX_TRACE_ID, CTX_USER_AGENT, CTX_USER_ID
from app.models.admin import User
from app.models.enums import OperateType
from app.models.log import OperateLog

_DEFAULT_DIFF_EXCLUDES = frozenset({"password", "password_hash", "updated_at"})


def compute_field_diff(
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    *,
    exclude_fields: Iterable[str] = _DEFAULT_DIFF_EXCLUDES,
) -> dict[str, Any]:
    """计算变更前后字段差异结构，用于写入 OperateLog.extra。"""
    excluded = set(exclude_fields)
    before_clean = {k: v for k, v in (before or {}).items() if k not in excluded}
    after_clean = {k: v for k, v in (after or {}).items() if k not in excluded}

    changes: dict[str, dict[str, Any]] = {}
    for key in sorted(set(before_clean) | set(after_clean)):
        old_val = before_clean.get(key)
        new_val = after_clean.get(key)
        if old_val != new_val:
            changes[key] = {"old": old_val, "new": new_val}

    return {
        "before": before_clean,
        "after": after_clean,
        "changes": changes,
    }


async def record_operate_log(
    session: AsyncSession,
    *,
    type: str,
    sub_type: OperateType | int,
    biz_id: str | int | None = None,
    action: str,
    success: bool = True,
    extra: dict[str, Any] | None = None,
    user_id: int | None = None,
    username: str | None = None,
    request_method: str = "",
    request_url: str = "",
) -> OperateLog:
    """记录业务语义操作日志，自动补齐 CTX_USER_ID、CTX_TRACE_ID、CTX_CLIENT_IP 与 CTX_USER_AGENT。"""
    effective_user_id = user_id if user_id is not None else (CTX_USER_ID.get() or None)
    effective_username = username
    if effective_username is None:
        if effective_user_id is not None:
            resolved_name = await session.scalar(select(User.username).where(User.id == effective_user_id))
            effective_username = resolved_name or ""
        else:
            effective_username = ""

    agent_meta = CTX_AGENT_META.get()
    effective_action = action
    effective_extra = extra
    if agent_meta:
        effective_action = action if action.startswith("[AI助手]") else f"[AI助手] {action}"
        effective_extra = {**(extra or {}), "ai_agent": dict(agent_meta)}

    sub_type_val = sub_type.value if isinstance(sub_type, OperateType) else int(sub_type)
    log_obj = OperateLog(
        trace_id=CTX_TRACE_ID.get()[:64],
        user_id=effective_user_id,
        username=effective_username[:64],
        type=type[:64],
        sub_type=sub_type_val,
        biz_id=str(biz_id)[:64] if biz_id is not None else None,
        action=effective_action[:500],
        success=success,
        extra=effective_extra,
        request_method=request_method[:10],
        request_url=request_url[:500],
        user_ip=CTX_CLIENT_IP.get()[:64],
        user_agent=CTX_USER_AGENT.get()[:512],
    )
    session.add(log_obj)
    await session.flush()
    return log_obj
