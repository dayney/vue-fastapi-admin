from typing import Any, Optional

from pydantic import BaseModel, Field

from app.models.enums import JobStatus


class JobCreate(BaseModel):
    """创建定时任务请求模型。"""

    name: str = Field(..., min_length=1, max_length=100, description="任务名称")
    handler_name: str = Field(..., min_length=1, max_length=100, description="内置处理器名称")
    handler_param: Optional[dict[str, Any]] = Field(default_factory=dict, description="处理器参数")
    cron_expression: str = Field(..., min_length=1, max_length=64, description="5段Cron表达式")
    status: JobStatus = Field(JobStatus.NORMAL, description="任务状态(0正常 1暂停)")
    retry_count: int = Field(0, ge=0, le=10, description="重试次数")
    retry_interval: int = Field(0, ge=0, le=3600, description="重试间隔(秒)")
    monitor_timeout: int = Field(0, ge=0, le=86400, description="监控超时(秒)")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class JobUpdate(BaseModel):
    """更新定时任务请求模型。"""

    id: int = Field(..., description="任务ID")
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="任务名称")
    handler_name: Optional[str] = Field(None, min_length=1, max_length=100, description="内置处理器名称")
    handler_param: Optional[dict[str, Any]] = Field(None, description="处理器参数")
    cron_expression: Optional[str] = Field(None, min_length=1, max_length=64, description="5段Cron表达式")
    status: Optional[JobStatus] = Field(None, description="任务状态(0正常 1暂停)")
    retry_count: Optional[int] = Field(None, ge=0, le=10, description="重试次数")
    retry_interval: Optional[int] = Field(None, ge=0, le=3600, description="重试间隔(秒)")
    monitor_timeout: Optional[int] = Field(None, ge=0, le=86400, description="监控超时(秒)")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class JobToggleStatusIn(BaseModel):
    """切换定时任务状态请求模型。"""

    id: int = Field(..., description="任务ID")
    status: Optional[JobStatus] = Field(None, description="目标状态(0正常 1暂停)，不传则自动翻转")


class JobRunIn(BaseModel):
    """立即执行定时任务请求模型。"""

    id: int = Field(..., description="任务ID")
