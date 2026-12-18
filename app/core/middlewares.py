import asyncio
import json
import re
import uuid
from collections.abc import AsyncGenerator, Iterator, Sequence
from datetime import datetime
from typing import Any

from fastapi import FastAPI
from fastapi.responses import Response
from fastapi.routing import APIRoute
from starlette.datastructures import MutableHeaders
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core import database
from app.core.ctx import CTX_CLIENT_IP, CTX_TRACE_ID, CTX_USER_AGENT, CTX_USER_ID
from app.core.dependency import AuthControl
from app.log import logger
from app.models.admin import AuditLog

from .bgtask import BgTasks

# 审计日志入库前需要脱敏的敏感字段集合
SENSITIVE_FIELDS = frozenset({"password", "old_password", "new_password"})

# 追踪正在后台异步落库的审计日志任务，避免被 GC 回收及便于优雅停机等待
_pending_audit_tasks: set[asyncio.Task[Any]] = set()


async def flush_pending_audit_logs() -> None:
    """等待所有已投递的后台审计日志写入任务完成（供优雅停机或测试刷新使用）。"""
    while _pending_audit_tasks:
        tasks = list(_pending_audit_tasks)
        await asyncio.gather(*tasks, return_exceptions=True)


def mask_sensitive_fields(value: Any) -> Any:
    """递归替换请求参数中的敏感密码字段，避免明文密码写入日志。"""
    if isinstance(value, dict):
        return {k: "***" if k in SENSITIVE_FIELDS else mask_sensitive_fields(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_sensitive_fields(item) for item in value]
    return value


def _iter_api_routes(routes: Sequence[Any]) -> Iterator[Any]:
    """遍历有效 API 路由，兼容直接挂载的 APIRoute 与 FastAPI 0.168+ 的 _IncludedRouter。"""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "effective_route_contexts"):
            for route_context in route.effective_route_contexts():
                if isinstance(route_context.original_route, APIRoute):
                    yield route_context


class RequestContextMiddleware:
    """请求链路上下文中间件：生成/透传 X-Request-ID 并写入 trace_id、IP、UA 上下文变量。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @staticmethod
    def _extract_client_ip(scope: Scope, headers: dict[bytes, bytes]) -> str:
        forwarded_for = headers.get(b"x-forwarded-for", b"").decode("latin-1").strip()
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()[:64]
        real_ip = headers.get(b"x-real-ip", b"").decode("latin-1").strip()
        if real_ip:
            return real_ip[:64]
        client = scope.get("client")
        if client and client[0]:
            return str(client[0])[:64]
        return ""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw_headers = dict(scope.get("headers") or ())
        incoming_request_id = raw_headers.get(b"x-request-id", b"").decode("latin-1").strip()
        trace_id = (incoming_request_id or uuid.uuid4().hex)[:64]
        client_ip = self._extract_client_ip(scope, raw_headers)
        user_agent = raw_headers.get(b"user-agent", b"").decode("utf-8", errors="replace")[:512]

        state = scope.setdefault("state", {})
        state["trace_id"] = trace_id
        state["client_ip"] = client_ip
        state["user_agent"] = user_agent

        trace_token = CTX_TRACE_ID.set(trace_id)
        ip_token = CTX_CLIENT_IP.set(client_ip)
        ua_token = CTX_USER_AGENT.set(user_agent)
        user_token = CTX_USER_ID.set(0)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = trace_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            CTX_USER_ID.reset(user_token)
            CTX_USER_AGENT.reset(ua_token)
            CTX_CLIENT_IP.reset(ip_token)
            CTX_TRACE_ID.reset(trace_token)


class SimpleBaseMiddleware:
    """基于原生 ASGI 的轻量中间件基类。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)

        response = await self.before_request(request) or self.app
        await response(request.scope, request.receive, send)
        await self.after_request(request)

    async def before_request(self, request: Request):
        return self.app

    async def after_request(self, request: Request):
        return None


class BackGroundTaskMiddleware(SimpleBaseMiddleware):
    """后台任务上下文初始化与请求后触发执行中间件。"""

    async def before_request(self, request):
        await BgTasks.init_bg_tasks_obj()

    async def after_request(self, request):
        await BgTasks.execute_tasks()


class HttpAuditLogMiddleware(BaseHTTPMiddleware):
    """HTTP 操作审计日志中间件，通过独立数据库会话异步落库请求与响应详情。"""

    def __init__(self, app, methods: list[str], exclude_paths: list[str]):
        super().__init__(app)
        self.methods = methods
        self.exclude_paths = exclude_paths
        self.audit_log_paths = ["/api/v1/auditlog/list"]
        self.max_body_size = 1024 * 1024  # 1MB 响应体大小限制

    async def get_request_args(self, request: Request) -> dict[str, Any]:
        """提取并脱敏请求查询参数与请求体参数。"""
        args: dict[str, Any] = {}
        for key, value in request.query_params.items():
            args[key] = value

        if request.method in ["POST", "PUT", "PATCH"]:
            try:
                body = await request.json()
                if isinstance(body, dict):
                    args.update(body)
            except json.JSONDecodeError:
                try:
                    body = await request.form()
                    for k, v in body.items():
                        if hasattr(v, "filename"):  # 文件上传行为
                            args[k] = v.filename
                        elif isinstance(v, list) and v and hasattr(v[0], "filename"):
                            args[k] = [file.filename for file in v]
                        else:
                            args[k] = v
                except Exception:
                    pass

        return mask_sensitive_fields(args)

    async def get_response_body(self, request: Request, response: Response) -> Any:
        """读取响应体内容并解析为可写入 JSONB 的数据结构。"""
        content_length = response.headers.get("content-length")
        if content_length and int(content_length) > self.max_body_size:
            return {"code": 0, "msg": "Response too large to log", "data": None}

        if hasattr(response, "body"):
            body = response.body
        else:
            body_chunks = []
            async for chunk in response.body_iterator:
                if not isinstance(chunk, bytes):
                    chunk = chunk.encode(response.charset)
                body_chunks.append(chunk)

            response.body_iterator = self._async_iter(body_chunks)
            body = b"".join(body_chunks)

        if any(request.url.path.startswith(path) for path in self.audit_log_paths):
            try:
                data = self.lenient_json(body)
                # 只保留基本信息，去除详细的响应内容
                if isinstance(data, dict):
                    data.pop("response_body", None)
                    if "data" in data and isinstance(data["data"], list):
                        for item in data["data"]:
                            item.pop("response_body", None)
                return data
            except Exception:
                return None

        return self.lenient_json(body)

    def lenient_json(self, v: Any) -> Any:
        """宽松解析 JSON 字符串或字节串，确保返回值可安全存入 JSONB 列。"""
        if isinstance(v, bytes):
            if not v:
                return None
            try:
                return json.loads(v)
            except (ValueError, TypeError):
                return v.decode("utf-8", errors="replace")
        if isinstance(v, str):
            if not v:
                return None
            try:
                return json.loads(v)
            except (ValueError, TypeError):
                return v
        return v

    async def _async_iter(self, items: list[bytes]) -> AsyncGenerator[bytes, None]:
        for item in items:
            yield item

    async def get_request_log(self, request: Request, response: Response) -> dict[str, Any]:
        """提取审计日志的基础路由信息与请求链路上下文。"""
        trace_id = CTX_TRACE_ID.get() or getattr(request.state, "trace_id", "")
        user_ip = CTX_CLIENT_IP.get() or getattr(request.state, "client_ip", "")
        user_agent = CTX_USER_AGENT.get() or getattr(request.state, "user_agent", "")
        data: dict[str, Any] = {
            "path": request.url.path,
            "status": response.status_code,
            "method": request.method,
            "module": "",
            "summary": "",
            "trace_id": trace_id,
            "user_ip": user_ip,
            "user_agent": user_agent,
            "user_id": 0,
            "username": "",
        }
        app: FastAPI = request.app
        for route in _iter_api_routes(app.routes):
            if route.path_regex.match(request.url.path) and request.method in route.methods:
                data["module"] = ",".join(str(tag) for tag in route.tags) if route.tags else ""
                data["summary"] = route.summary or ""
                break
        return data

    @staticmethod
    async def _persist_audit_log(data: dict[str, Any], token: str | None) -> None:
        """使用独立数据库会话异步解析用户信息并写入审计日志。"""
        try:
            async with database.AsyncSessionLocal() as session:
                if token:
                    try:
                        user_obj = await AuthControl.verify_token_user(session, token, expected_type="access")
                        data["user_id"] = int(user_obj.id)
                        data["username"] = user_obj.username
                    except Exception:
                        data["user_id"] = 0
                        data["username"] = ""
                session.add(AuditLog(**data))
                await session.commit()
        except Exception as exc:
            logger.exception(f"异步写入审计日志失败 [trace_id={data.get('trace_id', '')}]: {exc}")

    async def before_request(self, request: Request):
        request_args = await self.get_request_args(request)
        request.state.request_args = request_args

    async def after_request(self, request: Request, response: Response, process_time: int):
        if request.method in self.methods:
            for path in self.exclude_paths:
                if re.search(path, request.url.path, re.I) is not None:
                    return response
            data = await self.get_request_log(request=request, response=response)
            data["response_time"] = process_time
            data["request_args"] = getattr(request.state, "request_args", None)
            data["response_body"] = await self.get_response_body(request, response)
            token = request.headers.get("token")
            task = asyncio.create_task(self._persist_audit_log(data, token))
            _pending_audit_tasks.add(task)
            task.add_done_callback(_pending_audit_tasks.discard)

        return response

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start_time: datetime = datetime.now()
        await self.before_request(request)
        response = await call_next(request)
        end_time: datetime = datetime.now()
        process_time = int((end_time.timestamp() - start_time.timestamp()) * 1000)
        await self.after_request(request, response, process_time)
        return response
