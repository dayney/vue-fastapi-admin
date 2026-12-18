import re
from datetime import datetime, timezone
from typing import Any

from fastapi.exceptions import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.notify import send_notify
from app.core.crud import CRUDBase
from app.models.admin import Dept, DeptClosure, Role, User, user_role
from app.models.base import orm_to_dict
from app.models.enums import CommonStatus
from app.models.notice import Notice, NotifyMessage
from app.schemas.notices import NoticeCreate, NoticePublishIn, NoticeUpdate

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


def _build_notice_summary(title: str, content: str, max_length: int = 120) -> str:
    """将富文本公告内容转换为纯文本摘要，为空时回退使用公告标题。"""
    plain = _HTML_TAG_RE.sub(" ", content or "")
    plain = _WHITESPACE_RE.sub(" ", plain).strip()
    if not plain:
        return title
    if len(plain) <= max_length:
        return plain
    return f"{plain[: max_length - 3]}..."


class NoticeController(CRUDBase[Notice, NoticeCreate, NoticeUpdate]):
    """通知公告控制器。"""

    def __init__(self) -> None:
        super().__init__(model=Notice)

    async def create_notice(self, session: AsyncSession, obj_in: NoticeCreate) -> Notice:
        """创建通知公告记录。"""
        data = obj_in.model_dump()
        data["type"] = obj_in.type.value
        data["status"] = obj_in.status.value
        return await self.create(session, obj_in=data)

    async def update_notice(self, session: AsyncSession, obj_in: NoticeUpdate) -> Notice:
        """更新通知公告记录并校验发布范围与目标 ID 一致性。"""
        notice = await self.get(session, id=obj_in.id)
        update_data = obj_in.model_dump(exclude_unset=True, exclude={"id"})
        if "type" in update_data and obj_in.type is not None:
            update_data["type"] = obj_in.type.value
        if "status" in update_data and obj_in.status is not None:
            update_data["status"] = obj_in.status.value

        merged_scope = update_data.get("target_scope", notice.target_scope)
        merged_ids = update_data.get("target_ids", notice.target_ids)
        if merged_scope != "all" and not merged_ids:
            raise HTTPException(status_code=400, detail=f"发布范围为 {merged_scope} 时必须提供 target_ids")

        return await self.update(session, id=obj_in.id, obj_in=update_data)

    async def resolve_target_user_ids(
        self,
        session: AsyncSession,
        *,
        target_scope: str,
        target_ids: list[int] | None,
    ) -> list[int]:
        """按发布范围解析目标活跃用户 ID 列表。"""
        base_user_filter = (User.deleted_at.is_(None), User.status == CommonStatus.NORMAL.value)

        if target_scope == "all":
            rows = (await session.scalars(select(User.id).where(*base_user_filter))).all()
            return list(dict.fromkeys(int(uid) for uid in rows))

        ids = list(dict.fromkeys(int(item) for item in (target_ids or [])))
        if not ids:
            raise HTTPException(status_code=400, detail=f"发布范围为 {target_scope} 时必须指定目标 ID")

        if target_scope == "dept":
            descendant_stmt = (
                select(DeptClosure.descendant)
                .join(Dept, Dept.id == DeptClosure.descendant)
                .where(
                    DeptClosure.ancestor.in_(ids),
                    Dept.deleted_at.is_(None),
                    Dept.status == CommonStatus.NORMAL.value,
                )
            )
            dept_ids = list(dict.fromkeys(int(did) for did in (await session.scalars(descendant_stmt)).all()))
            if not dept_ids:
                return []
            user_stmt = select(User.id).where(*base_user_filter, User.dept_id.in_(dept_ids))
            rows = (await session.scalars(user_stmt)).all()
            return list(dict.fromkeys(int(uid) for uid in rows))

        if target_scope == "role":
            user_stmt = (
                select(User.id)
                .join(user_role, user_role.c.user_id == User.id)
                .join(Role, Role.id == user_role.c.role_id)
                .where(
                    *base_user_filter,
                    Role.id.in_(ids),
                    Role.deleted_at.is_(None),
                    Role.status == CommonStatus.NORMAL.value,
                )
            )
            rows = (await session.scalars(user_stmt)).all()
            return list(dict.fromkeys(int(uid) for uid in rows))

        if target_scope == "user":
            rows = (await session.scalars(select(User.id).where(*base_user_filter, User.id.in_(ids)))).all()
            return list(dict.fromkeys(int(uid) for uid in rows))

        raise HTTPException(status_code=400, detail=f"不支持的发布范围: {target_scope}")

    async def publish_notice(self, session: AsyncSession, req_in: NoticePublishIn) -> tuple[Notice, int]:
        """发布通知公告并按发布范围向目标用户批量发送站内信。"""
        notice = await self.get(session, id=req_in.id)
        if notice.status != CommonStatus.NORMAL.value:
            raise HTTPException(status_code=400, detail="停用状态的公告无法发布")

        if req_in.target_scope is not None:
            notice.target_scope = req_in.target_scope
        if req_in.target_ids is not None:
            notice.target_ids = req_in.target_ids

        target_user_ids = await self.resolve_target_user_ids(
            session,
            target_scope=notice.target_scope,
            target_ids=notice.target_ids,
        )
        notice.publish_time = datetime.now(timezone.utc)
        summary = _build_notice_summary(notice.title, notice.content)

        await send_notify(
            session,
            user_ids=target_user_ids,
            template_code="notice_broadcast",
            params={
                "title": notice.title,
                "summary": summary,
                "notice_id": notice.id,
            },
        )
        await session.flush()
        await session.refresh(notice)
        return notice, len(target_user_ids)

    async def get_latest_unread(self, session: AsyncSession, *, user_id: int) -> dict[str, Any] | None:
        """获取当前用户置顶或最新一条未读已发布公告（关联站内信未读状态）。"""
        unread_msgs = (
            await session.scalars(
                select(NotifyMessage)
                .where(
                    NotifyMessage.user_id == user_id,
                    NotifyMessage.template_code == "notice_broadcast",
                    NotifyMessage.read_status.is_(False),
                )
                .order_by(NotifyMessage.id.desc())
            )
        ).all()

        msg_by_notice_id: dict[int, NotifyMessage] = {}
        for msg in unread_msgs:
            params = msg.template_params or {}
            raw_notice_id = params.get("notice_id")
            if raw_notice_id is None:
                continue
            notice_id = int(raw_notice_id)
            if notice_id not in msg_by_notice_id:
                msg_by_notice_id[notice_id] = msg

        if not msg_by_notice_id:
            return None

        notice = await session.scalar(
            select(Notice)
            .where(
                Notice.id.in_(list(msg_by_notice_id.keys())),
                Notice.deleted_at.is_(None),
                Notice.status == CommonStatus.NORMAL.value,
                Notice.publish_time.is_not(None),
            )
            .order_by(Notice.is_top.desc(), Notice.publish_time.desc(), Notice.id.desc())
            .limit(1)
        )
        if notice is None:
            return None

        data = orm_to_dict(notice)
        data["notify_message_id"] = msg_by_notice_id[notice.id].id
        return data


notice_controller = NoticeController()
