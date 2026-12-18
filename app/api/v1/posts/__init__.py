from fastapi import APIRouter

from .posts import router

posts_router = APIRouter()
posts_router.include_router(router, tags=["岗位模块"])

__all__ = ["posts_router"]
