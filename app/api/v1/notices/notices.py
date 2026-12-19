from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.notice import notice_controller
from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import DependAuth, DependPermission
from app.core.operate_log import record_operate_log
from app.models.base import orm_to_dict
from app.models.enums import OperateType
from app.models.notice import Notice
from app.schemas.base import Success, SuccessExtra
from app.schemas.notices import NoticeCreate, NoticePublishIn, NoticeUpdate

router = APIRouter()


@router.get("/list", summary="查看通知公告列表", dependencies=[DependPermission])
async def list_notice(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    title: Optional[str] = Query(None, description="公告标题关键字"),
    type: Optional[int] = Query(None, description="公告类型(1通知 2公告)"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if title:
        where_clauses.append(Notice.title.contains(title))
    if type is not None:
        where_clauses.append(Notice.type == type)
    if status is not None:
        where_clauses.append(Notice.status == status)

    total, items = await notice_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[Notice.is_top.desc(), Notice.id.desc()],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/get", summary="查看通知公告详情", dependencies=[DependPermission])
async def get_notice(
    id: int = Query(..., description="公告ID"),
    session: AsyncSession = Depends(get_session),
):
    notice = await notice_controller.get(session, id=id)
    return Success(data=orm_to_dict(notice))


@router.post("/create", summary="创建通知公告", dependencies=[DependPermission])
async def create_notice(
    notice_in: NoticeCreate,
    session: AsyncSession = Depends(get_session),
):
    notice = await notice_controller.create_notice(session, obj_in=notice_in)
    await session.commit()
    return Success(msg="Created Successfully", data=orm_to_dict(notice))


@router.post("/update", summary="更新通知公告", dependencies=[DependPermission])
async def update_notice(
    notice_in: NoticeUpdate,
    session: AsyncSession = Depends(get_session),
):
    notice = await notice_controller.update_notice(session, obj_in=notice_in)
    await session.commit()
    return Success(msg="Update Successfully", data=orm_to_dict(notice))


@router.delete("/delete", summary="删除通知公告", dependencies=[DependPermission])
async def delete_notice(
    id: int = Query(..., description="公告ID"),
    session: AsyncSession = Depends(get_session),
):
    notice = await notice_controller.get(session, id=id)
    await notice_controller.remove(session, id=id)
    await record_operate_log(
        session,
        type="notice",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除公告 {notice.title}",
    )
    await session.commit()
    return Success(msg="Deleted Success")


@router.post("/publish", summary="发布通知公告并推送站内信", dependencies=[DependPermission])
async def publish_notice(
    req_in: NoticePublishIn,
    session: AsyncSession = Depends(get_session),
):
    notice, target_count = await notice_controller.publish_notice(session, req_in=req_in)
    await record_operate_log(
        session,
        type="notice",
        sub_type=OperateType.OTHER,
        biz_id=notice.id,
        action=f"发布公告 {notice.title}（推送 {target_count} 人）",
        extra={"target_scope": notice.target_scope, "target_count": target_count},
    )
    await session.commit()
    return Success(
        msg="发布成功",
        data={"notice": orm_to_dict(notice), "target_count": target_count},
    )


@router.get("/latest_unread", summary="获取当前用户置顶或最新未读重要公告", dependencies=[DependAuth])
async def get_latest_unread_notice(
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get()
    data = await notice_controller.get_latest_unread(session, user_id=user_id)
    return Success(data=data)
