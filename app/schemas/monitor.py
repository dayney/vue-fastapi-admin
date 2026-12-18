from typing import Any, Optional

from pydantic import BaseModel, Field


class HealthCheckOut(BaseModel):
    """存活探针响应模型。"""

    status: str = Field(..., description="服务状态")


class ReadinessCheckOut(BaseModel):
    """就绪探针响应模型。"""

    status: str = Field(..., description="就绪状态")
    database: str = Field(..., description="数据库连接状态")
    storage: str = Field(..., description="上传目录可写状态")
    backup: str = Field(..., description="备份目录可写状态")


class LoginTrendPoint(BaseModel):
    """近 7 天登录趋势数据点。"""

    date: str
    success_count: int
    fail_count: int
    total_count: int


class DashboardSummaryOut(BaseModel):
    """工作台首页真实统计数据响应模型。"""

    active_user_count: int
    total_user_count: int
    online_session_count: int
    today_login_count: int
    unprocessed_error_count: int
    unread_notify_count: int
    latest_backup: Optional[dict[str, Any]] = None
    login_trend_7d: list[LoginTrendPoint]
    recent_operate_logs: list[dict[str, Any]]
