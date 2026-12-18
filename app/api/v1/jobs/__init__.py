from fastapi import APIRouter

from .jobs import router

jobs_router = APIRouter()
jobs_router.include_router(router, tags=["定时任务"])

__all__ = ["jobs_router"]
