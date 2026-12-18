from fastapi import APIRouter

from .notices import router

notices_router = APIRouter()
notices_router.include_router(router, tags=["通知公告"])

__all__ = ["notices_router"]
