from fastapi import FastAPI
from fastapi.exceptions import (
    HTTPException,
    RequestValidationError,
    ResponseValidationError,
)
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, NoResultFound


class SettingNotFound(Exception):
    """配置项缺失异常。"""


class NotFoundError(Exception):
    """业务资源不存在异常（映射为 HTTP 404）。"""


async def NotFoundHandle(req: Request, exc: NotFoundError | NoResultFound) -> JSONResponse:
    """处理资源不存在异常与 SQLAlchemy NoResultFound，返回 404。"""
    content = {
        "code": 404,
        "msg": f"Object has not found, exc: {exc}, query_params: {req.query_params}",
    }
    return JSONResponse(content=content, status_code=404)


async def IntegrityHandle(_: Request, exc: IntegrityError) -> JSONResponse:
    """处理数据库唯一约束或外键完整性冲突，返回 400。"""
    content = {
        "code": 400,
        "msg": f"IntegrityError: {exc}",
    }
    return JSONResponse(content=content, status_code=400)


async def HttpExcHandle(_: Request, exc: HTTPException) -> JSONResponse:
    """处理 FastAPI HTTPException。"""
    content = {"code": exc.status_code, "msg": exc.detail, "data": None}
    return JSONResponse(content=content, status_code=exc.status_code)


async def RequestValidationHandle(_: Request, exc: RequestValidationError) -> JSONResponse:
    """处理请求参数校验失败异常。"""
    content = {"code": 422, "msg": f"RequestValidationError, {exc}"}
    return JSONResponse(content=content, status_code=422)


async def ResponseValidationHandle(_: Request, exc: ResponseValidationError) -> JSONResponse:
    """处理响应模型校验失败异常。"""
    content = {"code": 500, "msg": f"ResponseValidationError, {exc}"}
    return JSONResponse(content=content, status_code=500)


def register_exception_handlers(app: FastAPI) -> None:
    """向 FastAPI 应用注册全局异常处理器。"""
    app.add_exception_handler(NotFoundError, NotFoundHandle)
    app.add_exception_handler(NoResultFound, NotFoundHandle)
    app.add_exception_handler(IntegrityError, IntegrityHandle)
    app.add_exception_handler(HTTPException, HttpExcHandle)
    app.add_exception_handler(RequestValidationError, RequestValidationHandle)
    app.add_exception_handler(ResponseValidationError, ResponseValidationHandle)
