from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import CommonStatus, NoticeType

TargetScopeType = Literal["all", "dept", "role", "user"]


class NoticeCreate(BaseModel):
    """创建通知公告请求模型。"""

    title: str = Field(..., min_length=1, max_length=200, description="公告标题")
    content: str = Field("", description="公告内容")
    type: NoticeType = Field(NoticeType.NOTICE, description="公告类型(1通知 2公告)")
    status: CommonStatus = Field(CommonStatus.NORMAL, description="状态(0正常 1停用)")
    is_top: bool = Field(False, description="是否置顶")
    target_scope: TargetScopeType = Field("all", description="发布范围(all/dept/role/user)")
    target_ids: Optional[list[int]] = Field(None, description="目标ID列表")

    @model_validator(mode="after")
    def _validate_target_scope(self) -> "NoticeCreate":
        if self.target_scope != "all" and not self.target_ids:
            raise ValueError(f"发布范围为 {self.target_scope} 时必须提供 target_ids")
        return self


class NoticeUpdate(BaseModel):
    """更新通知公告请求模型。"""

    id: int = Field(..., description="公告ID")
    title: Optional[str] = Field(None, min_length=1, max_length=200, description="公告标题")
    content: Optional[str] = Field(None, description="公告内容")
    type: Optional[NoticeType] = Field(None, description="公告类型(1通知 2公告)")
    status: Optional[CommonStatus] = Field(None, description="状态(0正常 1停用)")
    is_top: Optional[bool] = Field(None, description="是否置顶")
    target_scope: Optional[TargetScopeType] = Field(None, description="发布范围(all/dept/role/user)")
    target_ids: Optional[list[int]] = Field(None, description="目标ID列表")


class NoticePublishIn(BaseModel):
    """发布通知公告请求模型。"""

    id: int = Field(..., description="公告ID")
    target_scope: Optional[TargetScopeType] = Field(None, description="可选覆盖发布范围(all/dept/role/user)")
    target_ids: Optional[list[int]] = Field(None, description="可选覆盖目标ID列表")


class NotifyTemplateCreate(BaseModel):
    """创建站内信模板请求模型。"""

    code: str = Field(..., min_length=1, max_length=64, description="模板编码")
    name: str = Field(..., min_length=1, max_length=100, description="模板名称")
    nickname: str = Field("系统通知", min_length=1, max_length=64, description="发送人名称")
    content: str = Field(..., min_length=1, description="模板内容")
    type: NoticeType = Field(NoticeType.NOTICE, description="消息类型(1通知 2公告)")
    params: Optional[list[str]] = Field(None, description="模板参数列表")
    status: CommonStatus = Field(CommonStatus.NORMAL, description="状态(0正常 1停用)")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class NotifyTemplateUpdate(BaseModel):
    """更新站内信模板请求模型。"""

    id: int = Field(..., description="模板ID")
    code: Optional[str] = Field(None, min_length=1, max_length=64, description="模板编码")
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="模板名称")
    nickname: Optional[str] = Field(None, min_length=1, max_length=64, description="发送人名称")
    content: Optional[str] = Field(None, min_length=1, description="模板内容")
    type: Optional[NoticeType] = Field(None, description="消息类型(1通知 2公告)")
    params: Optional[list[str]] = Field(None, description="模板参数列表")
    status: Optional[CommonStatus] = Field(None, description="状态(0正常 1停用)")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class NotifyReadIn(BaseModel):
    """单条站内信标记已读请求模型。"""

    id: int = Field(..., description="站内信消息ID")
