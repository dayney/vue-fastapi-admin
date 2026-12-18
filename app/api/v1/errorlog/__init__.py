from fastapi import APIRouter

from .errorlog import router

errorlog_router = APIRouter()
errorlog_router.include_router(router, tags=["异常日志"])

__all__ = ["errorlog_router"]
