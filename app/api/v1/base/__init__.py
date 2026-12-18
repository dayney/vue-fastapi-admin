from fastapi import APIRouter

from .base import router
from .security import router as security_router

base_router = APIRouter()
base_router.include_router(router, tags=["基础模块"])
base_router.include_router(security_router, tags=["基础模块"])

__all__ = ["base_router"]
