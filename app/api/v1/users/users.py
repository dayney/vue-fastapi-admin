import logging
from typing import Optional

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers.user import user_controller
from app.core.database import get_session
from app.models.admin import Dept, User
from app.models.base import orm_to_dict
from app.schemas.base import Fail, Success, SuccessExtra
from app.schemas.users import UserCreate, UserUpdate

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/list", summary="查看用户列表")
async def list_user(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    username: str = Query("", description="用户名称，用于搜索"),
    email: str = Query("", description="邮箱地址"),
    dept_id: Optional[int] = Query(None, description="部门ID"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if username:
        where_clauses.append(User.username.contains(username))
    if email:
        where_clauses.append(User.email.contains(email))
    if dept_id is not None:
        where_clauses.append(User.dept_id == dept_id)

    total, user_objs = await user_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[User.id],
        options=[selectinload(User.roles)],
    )
    data = [orm_to_dict(u, exclude_fields=["password"], m2m_fields=["roles"]) for u in user_objs]

    # ⚠️ [Bug Fix] 原实现循环内逐条查询部门，存在 N+1 查询且部门不存在时直接抛出 404 导致整个列表接口报错
    # 原因：遍历用户列表逐个调用 dept_controller.get(id=dept_id)，缺失记录会中断响应
    # 修复：收集全部有效 dept_id 后一次性批量查询 Dept 表并构建映射字典，不存在时回退为空字典 {}
    dept_ids = {item["dept_id"] for item in data if item.get("dept_id")}
    dept_map: dict[int, dict] = {}
    if dept_ids:
        depts = (await session.scalars(select(Dept).where(Dept.id.in_(dept_ids)))).all()
        dept_map = {dept.id: orm_to_dict(dept) for dept in depts}

    for item in data:
        cur_dept_id = item.pop("dept_id", None)
        item["dept"] = dept_map.get(cur_dept_id, {}) if cur_dept_id else {}

    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看用户")
async def get_user(
    user_id: int = Query(..., description="用户ID"),
    session: AsyncSession = Depends(get_session),
):
    user_obj = await user_controller.get(session, id=user_id)
    user_dict = orm_to_dict(user_obj, exclude_fields=["password"])
    return Success(data=user_dict)


@router.post("/create", summary="创建用户")
async def create_user(
    user_in: UserCreate,
    session: AsyncSession = Depends(get_session),
):
    user = await user_controller.get_by_email(session, user_in.email)
    if user:
        return Fail(code=400, msg="The user with this email already exists in the system.")
    new_user = await user_controller.create_user(session, obj_in=user_in)
    await user_controller.update_roles(session, new_user, user_in.role_ids or [])
    await session.commit()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新用户")
async def update_user(
    user_in: UserUpdate,
    session: AsyncSession = Depends(get_session),
):
    user = await user_controller.update(session, id=user_in.id, obj_in=user_in)
    await user_controller.update_roles(session, user, user_in.role_ids or [])
    await session.commit()
    return Success(msg="Updated Successfully")


@router.delete("/delete", summary="删除用户")
async def delete_user(
    user_id: int = Query(..., description="用户ID"),
    session: AsyncSession = Depends(get_session),
):
    await user_controller.remove(session, id=user_id)
    await session.commit()
    return Success(msg="Deleted Successfully")


@router.post("/reset_password", summary="重置密码")
async def reset_password(
    user_id: int = Body(..., description="用户ID", embed=True),
    session: AsyncSession = Depends(get_session),
):
    await user_controller.reset_password(session, user_id)
    await session.commit()
    return Success(msg="密码已重置为123456")
