import asyncio
import traceback
import uuid
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI
from fastapi.exceptions import (
    HTTPException,
    RequestValidationError,
    ResponseValidationError,
)
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, NoResultFound

from app.core import database
from app.core.ctx import CTX_CLIENT_IP, CTX_TRACE_ID, CTX_USER_AGENT, CTX_USER_ID
from app.log import logger
from app.models.enums import ErrorProcessStatus
from app.models.log import ErrorLog

_pending_error_tasks: set[asyncio.Task[Any]] = set()
# ⚠️ [Bug Fix] 原集合仅含 password 类字段，未与中间件 SENSITIVE_FIELDS 对齐，异常日志可能记录 api_key / token 明文。
# 原因：历史仅针对登录/改密场景维护了最小脱敏集合。
# 修复：扩展 _SENSITIVE_KEYS 覆盖 api_key / api_key_encrypted / secret / token / private_key 等敏感键。
_SENSITIVE_KEYS = frozenset(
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
    }
)


async def flush_pending_error_logs() -> None:
    """等待所有后台异常日志写入任务完成。"""
    while _pending_error_tasks:
        tasks = list(_pending_error_tasks)
        await asyncio.gather(*tasks, return_exceptions=True)


class SettingNotFound(Exception):
    """配置项缺失异常。"""


class NotFoundError(Exception):
    """业务资源不存在异常（映射为 HTTP 404）。"""


def _resolve_trace_id(req: Request) -> str:
    """优先从上下文或 request.state 获取当前请求的 trace_id。"""
    trace_id = CTX_TRACE_ID.get() or getattr(req.state, "trace_id", "")
    return trace_id or uuid.uuid4().hex


def _mask_params(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: "***" if k in _SENSITIVE_KEYS else _mask_params(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask_params(item) for item in value]
    return value


def _build_error_response(
    req: Request,
    *,
    code: int,
    msg: Any,
    status_code: int,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    trace_id = _resolve_trace_id(req)
    content = {
        "code": code,
        "msg": msg,
        "data": None,
        "trace_id": trace_id,
    }
    resp_headers = dict(headers or {})
    resp_headers["X-Request-ID"] = trace_id
    return JSONResponse(content=content, status_code=status_code, headers=resp_headers)


async def _persist_error_log(payload: dict[str, Any]) -> None:
    """使用独立数据库会话异步写入未捕获异常日志。"""
    try:
        async with database.AsyncSessionLocal() as session:
            session.add(ErrorLog(**payload))
            await session.commit()
    except Exception as log_exc:
        logger.exception(f"写入 ErrorLog 失败 [trace_id={payload.get('trace_id', '')}]: {log_exc}")


async def NotFoundHandle(req: Request, exc: NotFoundError | NoResultFound) -> JSONResponse:
    """处理资源不存在异常与 SQLAlchemy NoResultFound，返回 404。"""
    return _build_error_response(
        req,
        code=404,
        msg=f"Object has not found, exc: {exc}, query_params: {req.query_params}",
        status_code=404,
    )


async def IntegrityHandle(req: Request, exc: IntegrityError) -> JSONResponse:
    """处理数据库唯一约束或外键完整性冲突，返回 400。"""
    return _build_error_response(req, code=400, msg=f"IntegrityError: {exc}", status_code=400)


async def HttpExcHandle(req: Request, exc: HTTPException) -> JSONResponse:
    """处理 FastAPI HTTPException，透传自定义响应头（如 Retry-After）。"""
    return _build_error_response(
        req,
        code=exc.status_code,
        msg=exc.detail,
        status_code=exc.status_code,
        headers=exc.headers,
    )


async def RequestValidationHandle(req: Request, exc: RequestValidationError) -> JSONResponse:
    """处理请求参数校验失败异常。"""
    return _build_error_response(req, code=422, msg=f"RequestValidationError, {exc}", status_code=422)


async def ResponseValidationHandle(req: Request, exc: ResponseValidationError) -> JSONResponse:
    """处理响应模型校验失败异常。"""
    return _build_error_response(req, code=500, msg=f"ResponseValidationError, {exc}", status_code=500)


async def UnhandledExceptionHandle(req: Request, exc: Exception) -> JSONResponse:
    """全局兜底未捕获异常处理器：记录完整堆栈、异步写入 ErrorLog 并返回 500 + trace_id。"""
    trace_id = _resolve_trace_id(req)
    user_ip = CTX_CLIENT_IP.get() or getattr(req.state, "client_ip", "")
    user_agent = CTX_USER_AGENT.get() or getattr(req.state, "user_agent", "")
    user_id = CTX_USER_ID.get() or None
    stack_trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))

    logger.error(f"未捕获系统异常 [trace_id={trace_id}] {req.method} {req.url.path}: {exc}\n{stack_trace}")

    raw_params = getattr(req.state, "request_args", None)
    if raw_params is None:
        raw_params = dict(req.query_params)
    payload = {
        "trace_id": trace_id,
        "user_id": user_id,
        "request_method": req.method[:10],
        "request_url": str(req.url.path)[:500],
        "request_params": _mask_params(raw_params),
        "user_ip": user_ip[:64],
        "user_agent": user_agent[:512],
        "exception_name": type(exc).__name__[:128],
        "exception_message": str(exc),
        "exception_stack_trace": stack_trace,
        "process_status": ErrorProcessStatus.UNPROCESSED.value,
    }
    task = asyncio.create_task(_persist_error_log(payload))
    _pending_error_tasks.add(task)
    task.add_done_callback(_pending_error_tasks.discard)

    return _build_error_response(req, code=500, msg="Internal Server Error", status_code=500)


def register_exception_handlers(app: FastAPI) -> None:
    """向 FastAPI 应用注册全局异常处理器。"""
    app.add_exception_handler(NotFoundError, NotFoundHandle)
    app.add_exception_handler(NoResultFound, NotFoundHandle)
    app.add_exception_handler(IntegrityError, IntegrityHandle)
    app.add_exception_handler(HTTPException, HttpExcHandle)
    app.add_exception_handler(RequestValidationError, RequestValidationHandle)
    app.add_exception_handler(ResponseValidationError, ResponseValidationHandle)
    app.add_exception_handler(Exception, UnhandledExceptionHandle)
