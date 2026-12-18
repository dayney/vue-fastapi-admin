from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.notify import notify_controller, notify_template_controller
from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import DependAuth, DependPermission
from app.models.base import orm_to_dict
from app.models.notice import NotifyMessage, NotifyTemplate
from app.schemas.base import Success, SuccessExtra
from app.schemas.notices import NotifyReadIn, NotifyTemplateCreate, NotifyTemplateUpdate

router = APIRouter()


@router.get("/list", summary="查看站内信管理列表", dependencies=[DependPermission])
async def list_notify_messages(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    user_id: Optional[int] = Query(None, description="接收用户ID"),
    template_code: Optional[str] = Query(None, description="模板编码"),
    template_type: Optional[int] = Query(None, description="消息类型(1通知 2公告)"),
    read_status: Optional[bool] = Query(None, description="阅读状态"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if user_id is not None:
        where_clauses.append(NotifyMessage.user_id == user_id)
    if template_code:
        where_clauses.append(NotifyMessage.template_code.contains(template_code))
    if template_type is not None:
        where_clauses.append(NotifyMessage.template_type == template_type)
    if read_status is not None:
        where_clauses.append(NotifyMessage.read_status.is_(read_status))

    total, items = await notify_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[NotifyMessage.id.desc()],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


# ---------------------------------------------------------------------------
# 站内信模板管理（前缀 /notify/template）
# ---------------------------------------------------------------------------


@router.get("/template/list", summary="查看站内信模板列表", dependencies=[DependPermission])
async def list_notify_templates(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    code: Optional[str] = Query(None, description="模板编码"),
    name: Optional[str] = Query(None, description="模板名称"),
    type: Optional[int] = Query(None, description="消息类型(1通知 2公告)"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if code:
        where_clauses.append(NotifyTemplate.code.contains(code))
    if name:
        where_clauses.append(NotifyTemplate.name.contains(name))
    if type is not None:
        where_clauses.append(NotifyTemplate.type == type)
    if status is not None:
        where_clauses.append(NotifyTemplate.status == status)

    total, items = await notify_template_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[NotifyTemplate.id.desc()],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/template/get", summary="查看站内信模板详情", dependencies=[DependPermission])
async def get_notify_template(
    id: int = Query(..., description="模板ID"),
    session: AsyncSession = Depends(get_session),
):
    template = await notify_template_controller.get(session, id=id)
    return Success(data=orm_to_dict(template))


@router.post("/template/create", summary="创建站内信模板", dependencies=[DependPermission])
async def create_notify_template(
    template_in: NotifyTemplateCreate,
    session: AsyncSession = Depends(get_session),
):
    template = await notify_template_controller.create_template(session, obj_in=template_in)
    await session.commit()
    return Success(msg="Created Successfully", data=orm_to_dict(template))


@router.post("/template/update", summary="更新站内信模板", dependencies=[DependPermission])
async def update_notify_template(
    template_in: NotifyTemplateUpdate,
    session: AsyncSession = Depends(get_session),
):
    template = await notify_template_controller.update_template(session, obj_in=template_in)
    await session.commit()
    return Success(msg="Update Successfully", data=orm_to_dict(template))


@router.delete("/template/delete", summary="删除站内信模板", dependencies=[DependPermission])
async def delete_notify_template(
    id: int = Query(..., description="模板ID"),
    session: AsyncSession = Depends(get_session),
):
    await notify_template_controller.delete_template(session, id=id)
    await session.commit()
    return Success(msg="Deleted Success")


# ---------------------------------------------------------------------------
# 个人站内信接口（前缀 /notify/my，仅需登录 DependAuth）
# ---------------------------------------------------------------------------


@router.get("/my/list", summary="查看我的站内信列表", dependencies=[DependAuth])
async def list_my_notify(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    read_status: Optional[bool] = Query(None, description="阅读状态(false未读 true已读)"),
    template_type: Optional[int] = Query(None, description="消息类型(1通知 2公告)"),
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get()
    where_clauses = [NotifyMessage.user_id == user_id]
    if read_status is not None:
        where_clauses.append(NotifyMessage.read_status.is_(read_status))
    if template_type is not None:
        where_clauses.append(NotifyMessage.template_type == template_type)

    total, items = await notify_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[NotifyMessage.id.desc()],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/my/unread_count", summary="获取我的未读站内信数量", dependencies=[DependAuth])
async def get_my_unread_count(
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get()
    count = await notify_controller.get_unread_count(session, user_id=user_id)
    return Success(data={"count": count})


@router.post("/my/read", summary="标记单条站内信已读", dependencies=[DependAuth])
async def mark_my_notify_read(
    req_in: NotifyReadIn,
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get()
    msg = await notify_controller.mark_read(session, user_id=user_id, msg_id=req_in.id)
    await session.commit()
    return Success(msg="已标记已读", data=orm_to_dict(msg))


@router.post("/my/read_all", summary="全部站内信标记已读", dependencies=[DependAuth])
async def mark_all_my_notify_read(
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get()
    updated = await notify_controller.mark_all_read(session, user_id=user_id)
    await session.commit()
    return Success(msg="已全部标记已读", data={"updated": updated})
