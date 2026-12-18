from collections.abc import Sequence
from datetime import datetime, timezone
from string import Formatter
from typing import Any

from fastapi.exceptions import HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.core.exceptions import NotFoundError
from app.models.enums import CommonStatus
from app.models.notice import NotifyMessage, NotifyTemplate
from app.schemas.notices import NotifyTemplateCreate, NotifyTemplateUpdate


def extract_template_params(content: str) -> list[str]:
    """从模板内容中提取去重且有序的占位符参数名。"""
    keys: list[str] = []
    seen: set[str] = set()
    for _, field_name, _, _ in Formatter().parse(content):
        if field_name is None:
            continue
        if field_name == "":
            raise ValueError("模板内容不允许包含空占位符 {}")
        root_key = field_name.split(".")[0].split("[")[0]
        if root_key not in seen:
            seen.add(root_key)
            keys.append(root_key)
    return keys


async def send_notify(
    session: AsyncSession,
    *,
    user_ids: Sequence[int],
    template_code: str,
    params: dict[str, Any] | None = None,
) -> list[NotifyMessage]:
    """
    统一站内信发送入口（不私自 commit，交由调用方或路由层提交事务）。
    校验启用模板并渲染 `{key}` 占位符，缺失参数时直接抛出 ValueError（Fail-Fast）。
    """
    template = await session.scalar(select(NotifyTemplate).where(NotifyTemplate.code == template_code))
    if template is None:
        raise ValueError(f"站内信模板不存在: {template_code}")
    if template.status != CommonStatus.NORMAL.value:
        raise ValueError(f"站内信模板已停用: {template_code}")

    provided = dict(params) if params is not None else {}
    required_keys = extract_template_params(template.content)
    missing_keys = [key for key in required_keys if key not in provided]
    if missing_keys:
        raise ValueError(f"站内信模板 {template_code} 缺失参数: {', '.join(missing_keys)}")

    rendered_content = template.content.format_map(provided)
    unique_user_ids = list(dict.fromkeys(int(uid) for uid in user_ids))
    if not unique_user_ids:
        return []

    messages = [
        NotifyMessage(
            user_id=uid,
            template_id=template.id,
            template_code=template.code,
            template_nickname=template.nickname,
            template_content=rendered_content,
            template_type=template.type,
            template_params=provided,
            read_status=False,
        )
        for uid in unique_user_ids
    ]
    session.add_all(messages)
    await session.flush()
    return messages


class NotifyTemplateController(CRUDBase[NotifyTemplate, NotifyTemplateCreate, NotifyTemplateUpdate]):
    """站内信模板控制器。"""

    def __init__(self) -> None:
        super().__init__(model=NotifyTemplate)

    async def create_template(self, session: AsyncSession, obj_in: NotifyTemplateCreate) -> NotifyTemplate:
        """创建站内信模板，校验编码唯一性并自动提取占位符参数。"""
        exists = await session.scalar(select(NotifyTemplate.id).where(NotifyTemplate.code == obj_in.code).limit(1))
        if exists is not None:
            raise HTTPException(status_code=400, detail=f"模板编码 '{obj_in.code}' 已存在")

        data = obj_in.model_dump()
        data["type"] = obj_in.type.value
        data["status"] = obj_in.status.value
        if data["params"] is None:
            data["params"] = extract_template_params(obj_in.content)
        return await self.create(session, obj_in=data)

    async def update_template(self, session: AsyncSession, obj_in: NotifyTemplateUpdate) -> NotifyTemplate:
        """更新站内信模板，禁止修改内置模板编码。"""
        template = await self.get(session, id=obj_in.id)
        update_data = obj_in.model_dump(exclude_unset=True, exclude={"id"})

        if template.is_builtin and "code" in update_data and update_data["code"] != template.code:
            raise HTTPException(status_code=400, detail="内置站内信模板不允许修改编码")

        if "code" in update_data and update_data["code"] != template.code:
            dup_id = await session.scalar(
                select(NotifyTemplate.id)
                .where(NotifyTemplate.code == update_data["code"], NotifyTemplate.id != template.id)
                .limit(1)
            )
            if dup_id is not None:
                raise HTTPException(status_code=400, detail=f"模板编码 '{update_data['code']}' 已存在")

        if "type" in update_data and update_data["type"] is not None:
            update_data["type"] = obj_in.type.value if obj_in.type is not None else template.type
        if "status" in update_data and update_data["status"] is not None:
            update_data["status"] = obj_in.status.value if obj_in.status is not None else template.status
        if "content" in update_data and update_data["content"] is not None and "params" not in update_data:
            update_data["params"] = extract_template_params(update_data["content"])

        return await self.update(session, id=obj_in.id, obj_in=update_data)

    async def delete_template(self, session: AsyncSession, id: int) -> None:
        """删除站内信模板，内置模板禁止删除。"""
        template = await self.get(session, id=id)
        if template.is_builtin:
            raise HTTPException(status_code=400, detail="内置站内信模板不允许删除")
        await self.remove(session, id=id)


class NotifyMessageController(CRUDBase[NotifyMessage, BaseModel, BaseModel]):
    """站内信消息控制器。"""

    def __init__(self) -> None:
        super().__init__(model=NotifyMessage)

    async def get_unread_count(self, session: AsyncSession, *, user_id: int) -> int:
        """查询当前用户未读站内信数量。"""
        count = await session.scalar(
            select(func.count())
            .select_from(NotifyMessage)
            .where(NotifyMessage.user_id == user_id, NotifyMessage.read_status.is_(False))
        )
        return int(count or 0)

    async def mark_read(self, session: AsyncSession, *, user_id: int, msg_id: int) -> NotifyMessage:
        """将当前用户的指定站内信标记为已读。"""
        msg = await session.scalar(
            select(NotifyMessage).where(NotifyMessage.id == msg_id, NotifyMessage.user_id == user_id)
        )
        if msg is None:
            raise NotFoundError(f"NotifyMessage(id={msg_id}) 不存在")
        if not msg.read_status:
            msg.read_status = True
            msg.read_time = datetime.now(timezone.utc)
            await session.flush()
            await session.refresh(msg)
        return msg

    async def mark_all_read(self, session: AsyncSession, *, user_id: int) -> int:
        """将当前用户全部未读站内信标记为已读，返回更新条数。"""
        now = datetime.now(timezone.utc)
        result = await session.execute(
            update(NotifyMessage)
            .where(NotifyMessage.user_id == user_id, NotifyMessage.read_status.is_(False))
            .values(read_status=True, read_time=now)
        )
        await session.flush()
        return int(result.rowcount or 0)


notify_template_controller = NotifyTemplateController()
notify_controller = NotifyMessageController()
