from dataclasses import dataclass
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field
from starlette.types import ASGIApp, Receive, Scope, Send

from app.services.agent.policy import is_endpoint_denied

LoopbackMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]


class AgentAuditMeta(BaseModel):
    """写入 OperateLog.extra['ai_agent'] 的内部溯源元数据。"""

    conversation_id: int | None = None
    message_id: int | None = None
    approval_uid: str | None = None
    model_code: str = Field(..., min_length=1, max_length=64)
    tool_name: str = Field(..., min_length=1, max_length=128)
    user_prompt_excerpt: str = Field("", max_length=200)


@dataclass(frozen=True, slots=True)
class LoopbackResult:
    """ASGI 环回调用返回值。"""

    status_code: int
    ok: bool
    content_type: str
    json_body: Any
    raw_bytes: bytes
    headers: dict[str, str]


class _AgentMetaInjectWrapper:
    """进程内 ASGI 包装器：在转发给 FastAPI 前注入受信任的 _agent_internal_meta。"""

    def __init__(self, app: ASGIApp, meta_dict: dict[str, Any]) -> None:
        self._app = app
        self._meta_dict = meta_dict

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            state = scope.setdefault("state", {})
            state["_agent_internal_meta"] = self._meta_dict
        await self._app(scope, receive, send)


class AsgiLoopbackExecutor:
    """
    进程内 ASGI 环回执行器：
    1. 硬拦截 DENIED_AGENT_ENDPOINTS 黑名单（即使超管也拒绝进入路由）；
    2. 强制透传原用户 JWT token，100% 复用 AuthControl / PermissionControl / DataScope / 脱敏；
    3. 透传同一 X-Request-ID (trace_id) 并通过进程内 scope['state'] 注入受信任 AI 审计元数据。
    """

    def __init__(self, fastapi_app: ASGIApp) -> None:
        self._app = fastapi_app

    async def call(
        self,
        *,
        method: LoopbackMethod,
        path: str,
        user_token: str,
        trace_id: str,
        agent_meta: AgentAuditMeta,
        client_ip: str = "",
        user_agent: str = "",
        query_params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        multipart_files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> LoopbackResult:
        norm_method = method.upper()
        if is_endpoint_denied(norm_method, path):
            denied_payload = {
                "code": 403,
                "msg": "禁止 AI 助手调用该高危系统边界接口",
                "data": None,
            }
            return LoopbackResult(
                status_code=403,
                ok=False,
                content_type="application/json",
                json_body=denied_payload,
                raw_bytes=b"",
                headers={},
            )

        headers: dict[str, str] = {
            "token": user_token,
            "X-Request-ID": trace_id,
        }
        if client_ip:
            headers["X-Forwarded-For"] = client_ip
        if user_agent:
            headers["User-Agent"] = user_agent

        wrapped_app = _AgentMetaInjectWrapper(self._app, agent_meta.model_dump())
        transport = httpx.ASGITransport(app=wrapped_app)

        request_kwargs: dict[str, Any] = {
            "params": query_params,
            "headers": headers,
        }
        if multipart_files is not None:
            request_kwargs["files"] = multipart_files
        elif json_body is not None:
            request_kwargs["json"] = json_body

        async with httpx.AsyncClient(transport=transport, base_url="http://agent-loopback") as client:
            resp = await client.request(norm_method, path, **request_kwargs)

        content_type = resp.headers.get("content-type", "")
        parsed_json: Any = None
        if "json" in content_type.lower():
            try:
                parsed_json = resp.json()
            except ValueError:
                parsed_json = None

        return LoopbackResult(
            status_code=resp.status_code,
            ok=200 <= resp.status_code < 300,
            content_type=content_type,
            json_body=parsed_json,
            raw_bytes=resp.content,
            headers=dict(resp.headers),
        )
