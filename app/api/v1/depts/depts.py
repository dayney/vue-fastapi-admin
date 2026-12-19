from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.dept import dept_controller
from app.core.database import get_session
from app.core.dependency import AuthControl
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.admin import User
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.schemas.base import Success
from app.schemas.depts import DeptCreate, DeptUpdate

router = APIRouter()


@router.get("/list", summary="查看部门列表")
async def list_dept(
    name: Optional[str] = Query(None, description="部门名称"),
    session: AsyncSession = Depends(get_session),
):
    dept_tree = await dept_controller.get_dept_tree(session, name)
    return Success(data=dept_tree)


@router.get("/get", summary="查看部门")
async def get_dept(
    id: int = Query(..., description="部门ID"),
    session: AsyncSession = Depends(get_session),
):
    dept_obj = await dept_controller.get(session, id=id)
    data = orm_to_dict(dept_obj)
    return Success(data=data)


@router.post("/create", summary="创建部门")
async def create_dept(
    dept_in: DeptCreate,
    session: AsyncSession = Depends(get_session),
):
    created = await dept_controller.create_dept(session, obj_in=dept_in)
    await record_operate_log(
        session,
        type="dept",
        sub_type=OperateType.CREATE,
        biz_id=getattr(created, "id", None),
        action=f"创建部门 {dept_in.name}",
    )
    await session.commit()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新部门")
async def update_dept(
    dept_in: DeptUpdate,
    current_user: User = Depends(AuthControl.is_authed),
    session: AsyncSession = Depends(get_session),
):
    before_obj = await dept_controller.get(session, id=dept_in.id)
    before_snapshot = orm_to_dict(before_obj)
    updated = await dept_controller.update_dept(session, obj_in=dept_in, is_superuser=current_user.is_superuser)
    if updated is not None:
        await session.refresh(updated)
        after_snapshot = orm_to_dict(updated)
    else:
        after_snapshot = orm_to_dict(await dept_controller.get(session, id=dept_in.id))
    await record_operate_log(
        session,
        type="dept",
        sub_type=OperateType.UPDATE,
        biz_id=dept_in.id,
        action=f"更新部门 {after_snapshot.get('name', dept_in.id)}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    return Success(msg="Update Successfully")


@router.delete("/delete", summary="删除部门")
async def delete_dept(
    dept_id: int = Query(..., description="部门ID"),
    session: AsyncSession = Depends(get_session),
):
    dept_obj = await dept_controller.get(session, id=dept_id)
    await dept_controller.delete_dept(session, dept_id=dept_id)
    await record_operate_log(
        session,
        type="dept",
        sub_type=OperateType.DELETE,
        biz_id=dept_id,
        action=f"删除部门 {dept_obj.name}",
    )
    await session.commit()
    return Success(msg="Deleted Success")
