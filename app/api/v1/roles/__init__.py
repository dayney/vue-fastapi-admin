from fastapi import APIRouter

from .members import router as members_router
from .roles import router

roles_router = APIRouter()
roles_router.include_router(router, tags=["角色模块"])
roles_router.include_router(members_router, tags=["角色模块"])

__all__ = ["roles_router"]
