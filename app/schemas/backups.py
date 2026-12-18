from pydantic import BaseModel, Field


class BackupCreateIn(BaseModel):
    """立即创建数据库备份请求模型。"""

    include_uploads: bool = Field(False, description="是否同时打包上传目录")
