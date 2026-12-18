from pydantic import BaseModel, Field

from app.models.enums import MethodType


class BaseApi(BaseModel):
    path: str = Field(..., description="API路径", examples=["/api/v1/user/list"])
    summary: str = Field("", description="API简介", examples=["查看用户列表"])
    method: MethodType = Field(..., description="API方法", examples=["GET"])
    tags: str = Field(..., description="API标签", examples=["User"])
    is_public: bool = Field(False, description="是否免权限(仅需登录)")


class ApiCreate(BaseApi):
    pass


class ApiUpdate(BaseApi):
    id: int
