from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core import database
from app.core.exceptions import SettingNotFound, flush_pending_error_logs
from app.core.init_app import (
    make_middlewares,
    register_exceptions,
    register_routers,
)
from app.core.middlewares import flush_pending_audit_logs

try:
    from app.settings.config import settings
except ImportError:
    raise SettingNotFound("Can not import settings")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """管理应用生命周期：启动时保持数据库只读不写入种子数据，关闭时等待异步日志落库并释放连接池。"""
    yield
    await flush_pending_audit_logs()
    await flush_pending_error_logs()
    await database.engine.dispose()


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用实例。"""
    docs_url = "/docs" if settings.ENABLE_DOCS else None
    redoc_url = "/redoc" if settings.ENABLE_DOCS else None
    openapi_url = "/openapi.json" if settings.ENABLE_DOCS else None
    app = FastAPI(
        title=settings.APP_TITLE,
        description=settings.APP_DESCRIPTION,
        version=settings.VERSION,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        middleware=make_middlewares(),
        lifespan=lifespan,
    )
    register_exceptions(app)
    register_routers(app, prefix="/api")
    return app


app = create_app()
