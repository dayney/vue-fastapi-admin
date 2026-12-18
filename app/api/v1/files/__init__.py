from fastapi import APIRouter

from .files import router

files_router = APIRouter()
files_router.include_router(router, tags=["文件管理模块"])

__all__ = ["files_router"]
