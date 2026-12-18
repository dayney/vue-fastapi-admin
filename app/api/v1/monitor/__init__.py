from fastapi import APIRouter

from .monitor import health_router, router

monitor_router = APIRouter()
monitor_router.include_router(router, tags=["系统监控"])

__all__ = ["health_router", "monitor_router"]
