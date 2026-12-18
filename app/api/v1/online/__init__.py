from fastapi import APIRouter

from .online import router

online_router = APIRouter()
online_router.include_router(router, tags=["在线用户"])

__all__ = ["online_router"]
