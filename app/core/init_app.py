from fastapi import FastAPI
from fastapi.middleware import Middleware
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.core.exceptions import register_exception_handlers
from app.settings.config import settings

from .middlewares import BackGroundTaskMiddleware, HttpAuditLogMiddleware, RequestContextMiddleware


def make_middlewares() -> list[Middleware]:
    """构建应用全局中间件列表（外层到内层顺序）。"""
    middleware = [
        Middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
            allow_methods=settings.CORS_ALLOW_METHODS,
            allow_headers=settings.CORS_ALLOW_HEADERS,
        ),
        Middleware(RequestContextMiddleware),
        Middleware(BackGroundTaskMiddleware),
        Middleware(
            HttpAuditLogMiddleware,
            methods=["GET", "POST", "PUT", "DELETE"],
            exclude_paths=[
                "/api/v1/base/access_token",
                "/docs",
                "/redoc",
                "/openapi.json",
                "/health",
                "/ready",
            ],
        ),
    ]
    return middleware


def register_exceptions(app: FastAPI) -> None:
    """注册全局异常处理器。"""
    register_exception_handlers(app)


def register_routers(app: FastAPI, prefix: str = "/api") -> None:
    """挂载应用路由。"""
    app.include_router(api_router, prefix=prefix)
