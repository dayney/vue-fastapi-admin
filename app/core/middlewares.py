import json
import re
from collections.abc import AsyncGenerator, Iterator, Sequence
from datetime import datetime
from typing import Any

from fastapi import FastAPI
from fastapi.responses import Response
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core import database
from app.core.dependency import AuthControl
from app.models.admin import AuditLog

from .bgtask import BgTasks

# 审计日志入库前需要脱敏的敏感字段集合
SENSITIVE_FIELDS = frozenset({"password", "old_password", "new_password"})


def _mask_sensitive_fields(value: Any) -> Any:
    """递归替换请求参数中的敏感密码字段，避免明文密码写入审计日志。"""
    if isinstance(value, dict):
        return {k: "***" if k in SENSITIVE_FIELDS else _mask_sensitive_fields(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask_sensitive_fields(item) for item in value]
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
    """HTTP 操作审计日志中间件，使用独立数据库会话记录请求与响应详情。"""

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

        return _mask_sensitive_fields(args)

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

    async def get_request_log(self, request: Request, response: Response, session: AsyncSession) -> dict[str, Any]:
        """根据请求、响应对象及独立会话获取审计日志基础字段。"""
        data: dict[str, Any] = {
            "path": request.url.path,
            "status": response.status_code,
            "method": request.method,
            "module": "",
            "summary": "",
        }
        app: FastAPI = request.app
        for route in _iter_api_routes(app.routes):
            if route.path_regex.match(request.url.path) and request.method in route.methods:
                data["module"] = ",".join(str(tag) for tag in route.tags) if route.tags else ""
                data["summary"] = route.summary or ""
                break

        try:
            token = request.headers.get("token")
            user_obj = await AuthControl.is_authed(token=token, session=session) if token else None
            data["user_id"] = int(user_obj.id) if user_obj else 0
            data["username"] = user_obj.username if user_obj else ""
        except Exception:
            data["user_id"] = 0
            data["username"] = ""
        return data

    async def before_request(self, request: Request):
        request_args = await self.get_request_args(request)
        request.state.request_args = request_args

    async def after_request(self, request: Request, response: Response, process_time: int):
        if request.method in self.methods:
            for path in self.exclude_paths:
                if re.search(path, request.url.path, re.I) is not None:
                    return response
            async with database.AsyncSessionLocal() as session:
                data = await self.get_request_log(request=request, response=response, session=session)
                data["response_time"] = process_time
                data["request_args"] = request.state.request_args
                data["response_body"] = await self.get_response_body(request, response)
                session.add(AuditLog(**data))
                await session.commit()

        return response

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start_time: datetime = datetime.now()
        await self.before_request(request)
        response = await call_next(request)
        end_time: datetime = datetime.now()
        process_time = int((end_time.timestamp() - start_time.timestamp()) * 1000)
        await self.after_request(request, response, process_time)
        return response
