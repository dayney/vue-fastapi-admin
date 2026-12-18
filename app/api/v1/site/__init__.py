from fastapi import APIRouter

from .site import router

site_router = APIRouter()
site_router.include_router(router, tags=["站点配置模块"])

__all__ = ["site_router"]
