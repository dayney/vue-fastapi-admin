from fastapi import APIRouter

from .backups import router

backups_router = APIRouter()
backups_router.include_router(router, tags=["数据库备份"])

__all__ = ["backups_router"]
