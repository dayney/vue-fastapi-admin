import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.data_scope import get_user_effective_apis
from app.models.admin import User


class ActionRisk(StrEnum):
    """AI 工具调用风险等级。"""

    READ = "read"
    WRITE = "write"
    DESTRUCTIVE = "destructive"


# 即使超级管理员登录，也绝对禁止 AI 环回调用的系统边界接口
DENIED_AGENT_ENDPOINTS: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/api/v1/base/access_token"),
        ("POST", "/api/v1/base/refresh_token"),
        ("POST", "/api/v1/base/update_password"),
        ("POST", "/api/v1/backup/restore"),
        ("GET", "/api/v1/file/download/{file_id}"),
    }
)

_DESTRUCTIVE_PATH_KEYWORDS: tuple[str, ...] = (
    "/delete",
    "/batch_delete",
    "/batch_status",
    "/reset_password",
    "/force_logout",
    "/authorize",
    "/backup/restore",
    "/ai-model/",
)

_LLM_SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "old_password",
        "new_password",
        "password_hash",
        "api_key",
        "api_key_encrypted",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "private_key",
        "authorization",
    }
)

_EPHEMERAL_MASK_PLACEHOLDER = "***(已通过阅后即焚安全卡片交付)"
_PATH_PARAM_RE = re.compile(r"\{[^/]+\}")


def _compile_path_pattern(template: str) -> re.Pattern[str]:
    """将含 {param} 占位符的 FastAPI 路由模板编译为整路径正则。"""
    escaped_parts: list[str] = []
    pos = 0
    for match in _PATH_PARAM_RE.finditer(template):
        escaped_parts.append(re.escape(template[pos : match.start()]))
        escaped_parts.append(r"[^/]+")
        pos = match.end()
    escaped_parts.append(re.escape(template[pos:]))
    return re.compile("^" + "".join(escaped_parts) + "$")


_DENIED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (method.upper(), _compile_path_pattern(path)) for method, path in DENIED_AGENT_ENDPOINTS
)


def _match_method_path(method: str, path: str, candidates: frozenset[tuple[str, str]]) -> bool:
    norm_method = method.upper()
    norm_path = path.rstrip("/") or "/"
    for cand_method, cand_path in candidates:
        if cand_method.upper() != norm_method:
            continue
        norm_cand = cand_path.rstrip("/") or "/"
        if norm_cand == norm_path:
            return True
        if "{" in norm_cand and _compile_path_pattern(norm_cand).match(norm_path):
            return True
    return False


def is_endpoint_denied(method: str, path: str) -> bool:
    """检查目标方法与路径是否命中 AI 系统边界黑名单（同时支持精确路径与模板路径匹配）。"""
    norm_method = method.upper()
    norm_path = path.rstrip("/") or "/"
    for denied_method, pattern in _DENIED_PATTERNS:
        if denied_method == norm_method and pattern.match(norm_path):
            return True
    return False


@dataclass(frozen=True, slots=True)
class AuthorizedToolScope:
    """当前用户在 AI 助手内的有效接口权限边界。"""

    user_id: int
    is_superuser: bool
    allowed_apis: frozenset[tuple[str, str]]

    def can_call(self, method: str, path: str) -> bool:
        """判断当前用户是否可通过 AI 助手调用目标接口（黑名单优先级最高）。"""
        if is_endpoint_denied(method, path):
            return False
        if self.is_superuser:
            return True
        return _match_method_path(method, path, self.allowed_apis)


async def resolve_agent_scope(session: AsyncSession, current_user: User) -> AuthorizedToolScope:
    """复用 RBAC 权限缓存计算当前用户在 AI 助手内的有效接口边界（并硬剔除黑名单）。"""
    raw_apis = await get_user_effective_apis(session, current_user.id)
    filtered = frozenset((m.upper(), p) for m, p in raw_apis if not is_endpoint_denied(m, p))
    return AuthorizedToolScope(
        user_id=int(current_user.id),
        is_superuser=bool(current_user.is_superuser),
        allowed_apis=filtered,
    )


def classify_action_risk(method: str, path: str) -> ActionRisk:
    """按 HTTP 方法与路径语义判定操作风险等级（未知方法 Fail-Fast 抛 ValueError）。"""
    norm_method = method.upper()
    if norm_method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
        raise ValueError(f"不支持的 HTTP 方法用于风险分级: {method}")

    norm_path = path.lower()
    if norm_method == "DELETE" or any(keyword in norm_path for keyword in _DESTRUCTIVE_PATH_KEYWORDS):
        return ActionRisk.DESTRUCTIVE
    if norm_method == "GET":
        return ActionRisk.READ
    return ActionRisk.WRITE


def sanitize_tool_output_for_llm(payload: Any) -> Any:
    """工具返回结果进入 LLM 上下文前的递归脱敏，防止密钥/密码外泄给上游模型。"""
    if isinstance(payload, dict):
        return {
            key: "***" if key.lower() in _LLM_SENSITIVE_KEYS else sanitize_tool_output_for_llm(value)
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [sanitize_tool_output_for_llm(item) for item in payload]
    return payload


def extract_ephemeral_secret(tool_name: str, payload: Any) -> tuple[Any, dict[str, Any] | None]:
    """
    从工具响应中剥离一次性敏感明文（如重置密码产生的 new_password）。
    返回 (脱敏后的可落库快照, 可选的一次性阅后即焚安全卡片字典)。
    """
    if not isinstance(payload, dict):
        return payload, None

    extracted: str | None = None
    cloned = dict(payload)

    direct_pwd = cloned.get("new_password")
    if isinstance(direct_pwd, str) and direct_pwd:
        extracted = direct_pwd
        cloned["new_password"] = _EPHEMERAL_MASK_PLACEHOLDER
    elif isinstance(cloned.get("data"), dict):
        nested = dict(cloned["data"])
        nested_pwd = nested.get("new_password")
        if isinstance(nested_pwd, str) and nested_pwd:
            extracted = nested_pwd
            nested["new_password"] = _EPHEMERAL_MASK_PLACEHOLDER
            cloned["data"] = nested

    if extracted is None:
        return payload, None

    secret_card = {
        "type": "password",
        "title": "一次性新密码（阅后即焚）",
        "tool_name": tool_name,
        "value": extracted,
        "warning": "仅本次展示，刷新页面后不可再查",
    }
    return cloned, secret_card
