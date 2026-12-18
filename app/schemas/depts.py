from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import CommonStatus


class BaseDept(BaseModel):
    name: str = Field(..., max_length=20, description="部门名称", examples=["研发中心"])
    desc: Optional[str] = Field("", max_length=500, description="备注", examples=["研发中心"])
    sort: int = Field(0, description="排序")
    parent_id: int = Field(0, description="父部门ID")
    leader_user_id: Optional[int] = Field(default=None, description="负责人用户ID")
    phone: Optional[str] = Field(default=None, max_length=20, description="联系电话")
    email: Optional[str] = Field(default=None, max_length=255, description="邮箱")
    status: int = Field(default=CommonStatus.NORMAL.value, description="状态(0正常 1停用)")


class DeptCreate(BaseDept):
    pass


class DeptUpdate(BaseModel):
    id: int
    name: Optional[str] = Field(default=None, max_length=20, description="部门名称")
    desc: Optional[str] = Field(default=None, max_length=500, description="备注")
    sort: Optional[int] = Field(default=None, description="排序")
    parent_id: Optional[int] = Field(default=None, description="父部门ID")
    leader_user_id: Optional[int] = Field(default=None, description="负责人用户ID")
    phone: Optional[str] = Field(default=None, max_length=20, description="联系电话")
    email: Optional[str] = Field(default=None, max_length=255, description="邮箱")
    status: Optional[int] = Field(default=None, description="状态(0正常 1停用)")

    def update_dict(self):
        return self.model_dump(exclude_unset=True, exclude={"id"})
