from datetime import datetime, timezone
from typing import Any, Optional

from fastapi.exceptions import HTTPException
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.crud import CRUDBase
from app.models.admin import Dept, Role, User
from app.models.enums import CommonStatus
from app.models.post import Post
from app.schemas.login import CredentialsSchema
from app.schemas.users import UserCreate, UserUpdate
from app.utils.password import generate_random_password, get_password_hash, verify_password


class UserController(CRUDBase[User, UserCreate, UserUpdate]):
    """用户管理控制器（基于 SQLAlchemy 2.0 AsyncSession）。"""

    def __init__(self) -> None:
        super().__init__(model=User)

    async def get_by_email(self, session: AsyncSession, email: str) -> Optional[User]:
        """按邮箱查询未软删除的单个用户。"""
        return await session.scalar(
            select(self.model).where(self.model.email == email, self.model.deleted_at.is_(None))
        )

    async def get_by_username(self, session: AsyncSession, username: str) -> Optional[User]:
        """按用户名查询未软删除的单个用户。"""
        return await session.scalar(
            select(self.model).where(self.model.username == username, self.model.deleted_at.is_(None))
        )

    @staticmethod
    async def _validate_dept_id(session: AsyncSession, dept_id: Optional[int]) -> None:
        if dept_id is None:
            return
        exists = await session.scalar(select(Dept.id).where(Dept.id == dept_id, Dept.deleted_at.is_(None)).limit(1))
        if exists is None:
            raise HTTPException(status_code=400, detail=f"部门(id={dept_id})不存在")

    async def create_user(self, session: AsyncSession, obj_in: UserCreate) -> User:
        """创建用户并对其明文密码执行 Argon2 哈希。"""
        obj_data = obj_in.model_dump(exclude={"role_ids", "post_ids"})
        if obj_data.get("dept_id") == 0:
            obj_data["dept_id"] = None
        await self._validate_dept_id(session, obj_data.get("dept_id"))
        obj_data["password"] = get_password_hash(password=obj_in.password)
        obj_data["password_updated_at"] = datetime.now(timezone.utc)
        return await self.create(session, obj_data)

    async def update(
        self,
        session: AsyncSession,
        id: int,
        obj_in: UserUpdate | dict[str, Any],
    ) -> User:
        """更新用户基础字段（自动剔除关联表字段并校验部门外键）。"""
        update_data: dict[str, Any]
        if isinstance(obj_in, UserUpdate):
            update_data = obj_in.model_dump(exclude_unset=True, exclude={"id", "role_ids", "post_ids"})
        else:
            update_data = {k: v for k, v in obj_in.items() if k not in {"id", "role_ids", "post_ids"}}
        if "dept_id" in update_data:
            if update_data["dept_id"] == 0:
                update_data["dept_id"] = None
            await self._validate_dept_id(session, update_data["dept_id"])
        return await super().update(session, id, update_data)

    async def update_last_login(self, session: AsyncSession, id: int, client_ip: str = "") -> None:
        """更新用户最后登录时间与登录 IP。"""
        user = await self.get(session, id)
        now = datetime.now(timezone.utc)
        user.last_login = now
        user.login_date = now
        if client_ip:
            user.login_ip = client_ip[:64]
        await session.flush()

    async def authenticate(self, session: AsyncSession, credentials: CredentialsSchema) -> User:
        """校验用户名、密码、账号状态与有效期，失败抛出 HTTPException(400)。"""
        user = await self.get_by_username(session, credentials.username)
        if not user:
            raise HTTPException(status_code=400, detail="无效的用户名")
        if not user.password or not verify_password(credentials.password, user.password):
            raise HTTPException(status_code=400, detail="密码错误!")
        if user.status != CommonStatus.NORMAL.value:
            raise HTTPException(status_code=400, detail="用户已被禁用")
        if user.expire_at is not None and user.expire_at <= datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="账号已过期")
        return user

    async def update_roles(self, session: AsyncSession, user: User, role_ids: list[int]) -> None:
        """校验角色 ID 存在性并全量替换用户关联角色。"""
        unique_role_ids = list(dict.fromkeys(role_ids))
        if unique_role_ids:
            roles = list(
                (
                    await session.scalars(select(Role).where(Role.id.in_(unique_role_ids), Role.deleted_at.is_(None)))
                ).all()
            )
            role_map = {role.id: role for role in roles}
            missing_ids = [role_id for role_id in unique_role_ids if role_id not in role_map]
            if missing_ids:
                raise HTTPException(status_code=400, detail=f"角色不存在: {missing_ids}")
            role_objs = [role_map[role_id] for role_id in unique_role_ids]
        else:
            role_objs = []

        if "roles" in inspect(user).unloaded:
            loaded_user = await session.scalar(select(User).options(selectinload(User.roles)).where(User.id == user.id))
            if loaded_user is not None:
                user = loaded_user

        user.roles = role_objs
        await session.flush()

    async def update_posts(self, session: AsyncSession, user: User, post_ids: list[int]) -> None:
        """校验岗位 ID 存在性并全量替换用户关联岗位。"""
        unique_post_ids = list(dict.fromkeys(post_ids))
        if unique_post_ids:
            posts = list(
                (
                    await session.scalars(select(Post).where(Post.id.in_(unique_post_ids), Post.deleted_at.is_(None)))
                ).all()
            )
            post_map = {post.id: post for post in posts}
            missing_ids = [post_id for post_id in unique_post_ids if post_id not in post_map]
            if missing_ids:
                raise HTTPException(status_code=400, detail=f"岗位不存在: {missing_ids}")
            post_objs = [post_map[post_id] for post_id in unique_post_ids]
        else:
            post_objs = []

        if "posts" in inspect(user).unloaded:
            loaded_user = await session.scalar(select(User).options(selectinload(User.posts)).where(User.id == user.id))
            if loaded_user is not None:
                user = loaded_user

        user.posts = post_objs
        await session.flush()

    async def reset_password(self, session: AsyncSession, user_id: int, new_password: Optional[str] = None) -> str:
        """重置非超级管理员密码（支持指定新密码或自动生成12位强密码），强制下次登录改密并刷新令牌版本。"""
        user_obj = await self.get(session, user_id)
        if user_obj.is_superuser:
            raise HTTPException(status_code=403, detail="不允许重置超级管理员密码")
        raw_password = new_password.strip() if new_password and new_password.strip() else generate_random_password(12)
        user_obj.password = get_password_hash(password=raw_password)
        user_obj.must_change_password = True
        user_obj.password_updated_at = datetime.now(timezone.utc)
        user_obj.token_version = (user_obj.token_version or 1) + 1
        await session.flush()
        return raw_password


user_controller = UserController()
