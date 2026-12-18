from fastapi import APIRouter

from .operatelog import router

operatelog_router = APIRouter()
operatelog_router.include_router(router, tags=["操作日志"])

__all__ = ["operatelog_router"]
