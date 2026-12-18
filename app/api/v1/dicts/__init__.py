from fastapi import APIRouter

from .dicts import router

dicts_router = APIRouter()
dicts_router.include_router(router, tags=["数据字典模块"])

__all__ = ["dicts_router"]
