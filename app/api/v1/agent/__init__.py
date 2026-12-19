from fastapi import APIRouter

from .analytics import router as analytics_router
from .chat import router as chat_router
from .models import router as models_router

ai_model_router = APIRouter()
ai_model_router.include_router(models_router, tags=["AI模型管理"])

ai_analytics_router = APIRouter()
ai_analytics_router.include_router(analytics_router, tags=["AI用量统计"])

agent_router = APIRouter()
agent_router.include_router(chat_router, tags=["AI助手"])
