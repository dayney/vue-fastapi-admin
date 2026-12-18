from fastapi import APIRouter

from .import_export import admin_router, preferences_router
from .users import router

users_router = APIRouter()
users_router.include_router(router, tags=["用户模块"])
users_router.include_router(admin_router, tags=["用户模块"])

user_preferences_router = APIRouter()
user_preferences_router.include_router(preferences_router, tags=["用户模块"])

__all__ = ["users_router", "user_preferences_router"]
