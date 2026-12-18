from fastapi import APIRouter

from .loginlog import router

loginlog_router = APIRouter()
loginlog_router.include_router(router, tags=["登录日志"])

__all__ = ["loginlog_router"]
