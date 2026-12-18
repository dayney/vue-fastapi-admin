from fastapi import APIRouter

from .notify import router

notify_router = APIRouter()
notify_router.include_router(router, tags=["站内信"])

__all__ = ["notify_router"]
