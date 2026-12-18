from fastapi import APIRouter

from .api_binding import router as api_binding_router
from .menus import router

menus_router = APIRouter()
menus_router.include_router(router, tags=["菜单模块"])
menus_router.include_router(api_binding_router, tags=["菜单模块"])

__all__ = ["menus_router"]
