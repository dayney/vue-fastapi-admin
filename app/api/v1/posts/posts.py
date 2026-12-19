import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.post import post_controller
from app.core.database import get_session
from app.core.dependency import DependAuth
from app.core.operate_log import compute_field_diff, record_operate_log
from app.models.base import orm_to_dict
from app.models.enums import CommonStatus, OperateType
from app.models.post import Post
from app.schemas.base import Success, SuccessExtra
from app.schemas.posts import PostCreate, PostUpdate
from app.settings.config import settings

router = APIRouter()


def _build_post_where_clauses(code: str, name: str, status: Optional[int]) -> list:
    clauses = []
    if code:
        clauses.append(Post.code.contains(code))
    if name:
        clauses.append(Post.name.contains(name))
    if status is not None:
        clauses.append(Post.status == status)
    return clauses


@router.get("/list", summary="查看岗位列表")
async def list_posts(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    code: str = Query("", description="岗位编码"),
    name: str = Query("", description="岗位名称"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = _build_post_where_clauses(code, name, status)
    total, posts = await post_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=(Post.sort, Post.id),
    )
    data = [orm_to_dict(post) for post in posts]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/all", summary="获取所有启用岗位", dependencies=[DependAuth])
async def list_all_active_posts(session: AsyncSession = Depends(get_session)):
    posts = await post_controller.list_active(session)
    return Success(data=[orm_to_dict(post) for post in posts])


@router.get("/get", summary="查看岗位")
async def get_post(
    id: int = Query(..., description="岗位ID"),
    session: AsyncSession = Depends(get_session),
):
    post_obj = await post_controller.get(session, id=id)
    return Success(data=orm_to_dict(post_obj))


@router.post("/create", summary="创建岗位")
async def create_post(
    post_in: PostCreate,
    session: AsyncSession = Depends(get_session),
):
    if await post_controller.is_code_exist(session, post_in.code):
        raise HTTPException(status_code=400, detail=f"岗位编码 '{post_in.code}' 已存在")
    if await post_controller.is_name_exist(session, post_in.name):
        raise HTTPException(status_code=400, detail=f"岗位名称 '{post_in.name}' 已存在")
    created = await post_controller.create(session, obj_in=post_in)
    await record_operate_log(
        session,
        type="post",
        sub_type=OperateType.CREATE,
        biz_id=created.id,
        action=f"创建岗位 {created.name} ({created.code})",
    )
    await session.commit()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新岗位")
async def update_post(
    post_in: PostUpdate,
    session: AsyncSession = Depends(get_session),
):
    existing = await post_controller.get(session, id=post_in.id)
    before_snapshot = orm_to_dict(existing)
    if post_in.code is not None and await post_controller.is_code_exist(session, post_in.code, exclude_id=post_in.id):
        raise HTTPException(status_code=400, detail=f"岗位编码 '{post_in.code}' 已存在")
    if post_in.name is not None and await post_controller.is_name_exist(session, post_in.name, exclude_id=post_in.id):
        raise HTTPException(status_code=400, detail=f"岗位名称 '{post_in.name}' 已存在")
    updated = await post_controller.update(session, id=post_in.id, obj_in=post_in)
    after_snapshot = orm_to_dict(updated)
    await record_operate_log(
        session,
        type="post",
        sub_type=OperateType.UPDATE,
        biz_id=updated.id,
        action=f"更新岗位 {updated.name}",
        extra=compute_field_diff(before_snapshot, after_snapshot),
    )
    await session.commit()
    return Success(msg="Updated Successfully")


@router.delete("/delete", summary="删除岗位")
async def delete_post(
    id: int = Query(..., description="岗位ID"),
    session: AsyncSession = Depends(get_session),
):
    post_obj = await post_controller.get(session, id=id)
    await post_controller.delete_post(session, post_id=id)
    await record_operate_log(
        session,
        type="post",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除岗位 {post_obj.name}",
    )
    await session.commit()
    return Success(msg="Deleted Success")


@router.get("/export", summary="导出岗位列表CSV")
async def export_posts(
    code: str = Query("", description="岗位编码"),
    name: str = Query("", description="岗位名称"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = [Post.deleted_at.is_(None), *_build_post_where_clauses(code, name, status)]
    posts = list((await session.scalars(select(Post).where(*where_clauses).order_by(Post.sort, Post.id))).all())

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "岗位编码", "岗位名称", "排序", "状态", "备注", "创建时间"])
    for post in posts:
        status_text = "正常" if post.status == CommonStatus.NORMAL.value else "停用"
        created_at_str = post.created_at.strftime(settings.DATETIME_FORMAT) if post.created_at else ""
        writer.writerow([post.id, post.code, post.name, post.sort, status_text, post.remark or "", created_at_str])

    await record_operate_log(
        session,
        type="post",
        sub_type=OperateType.EXPORT,
        action=f"导出岗位列表 CSV（{len(posts)} 条）",
    )
    await session.commit()
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="posts.csv"'},
    )
