from typing import Optional

from fastapi.exceptions import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.models.admin import User
from app.models.enums import CommonStatus
from app.models.post import Post, user_post
from app.schemas.posts import PostCreate, PostUpdate


class PostController(CRUDBase[Post, PostCreate, PostUpdate]):
    """岗位管理控制器（基于 SQLAlchemy 2.0 AsyncSession）。"""

    def __init__(self) -> None:
        super().__init__(model=Post)

    async def is_code_exist(self, session: AsyncSession, code: str, exclude_id: Optional[int] = None) -> bool:
        """检查岗位编码是否已存在（忽略已软删除记录）。"""
        stmt = select(self.model.id).where(self.model.code == code, self.model.deleted_at.is_(None))
        if exclude_id is not None:
            stmt = stmt.where(self.model.id != exclude_id)
        return (await session.scalar(stmt.limit(1))) is not None

    async def is_name_exist(self, session: AsyncSession, name: str, exclude_id: Optional[int] = None) -> bool:
        """检查岗位名称是否已存在（忽略已软删除记录）。"""
        stmt = select(self.model.id).where(self.model.name == name, self.model.deleted_at.is_(None))
        if exclude_id is not None:
            stmt = stmt.where(self.model.id != exclude_id)
        return (await session.scalar(stmt.limit(1))) is not None

    async def list_active(self, session: AsyncSession) -> list[Post]:
        """获取全部处于启用状态的岗位列表（供下拉选项使用）。"""
        stmt = (
            select(self.model)
            .where(self.model.deleted_at.is_(None), self.model.status == CommonStatus.NORMAL.value)
            .order_by(self.model.sort, self.model.id)
        )
        return list((await session.scalars(stmt)).all())

    async def delete_post(self, session: AsyncSession, post_id: int) -> None:
        """校验无未删除用户关联后软删除岗位，存在关联时直接抛出 HTTPException(400)。"""
        post_obj = await self.get(session, id=post_id)
        bound_user_count = await session.scalar(
            select(func.count())
            .select_from(user_post)
            .join(User, User.id == user_post.c.user_id)
            .where(user_post.c.post_id == post_id, User.deleted_at.is_(None))
        )
        if bound_user_count:
            raise HTTPException(status_code=400, detail=f"岗位 '{post_obj.name}' 已关联用户，无法删除")
        await self.remove(session, id=post_id)


post_controller = PostController()
