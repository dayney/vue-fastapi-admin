from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class FileRecordOut(BaseModel):
    """文件记录响应契约。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="文件ID")
    name: str = Field(..., description="原文件名")
    storage_path: str = Field(..., description="存储路径")
    url: str = Field(..., description="访问URL")
    mime_type: str = Field(..., description="MIME类型")
    size: int = Field(..., description="文件大小(字节)")
    sha256: str = Field(..., description="SHA256摘要")
    storage: str = Field(..., description="存储后端")
    is_public: bool = Field(..., description="是否公开访问")
    biz_type: Optional[str] = Field(default=None, description="业务类型")
    biz_id: Optional[int] = Field(default=None, description="业务对象ID")
    created_by: Optional[int] = Field(default=None, description="上传人ID")
    created_at: Optional[datetime] = Field(default=None, description="创建时间")


class FileAvatarOut(BaseModel):
    """用户头像上传响应契约。"""

    file_id: int = Field(..., description="头像文件ID")
    url: str = Field(..., description="头像访问URL")
