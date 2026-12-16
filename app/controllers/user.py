from datetime import datetime, timezone
from typing import Any, Optional

from fastapi.exceptions import HTTPException
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.crud import CRUDBase
from app.models.admin import Role, User
from app.schemas.login import CredentialsSchema
from app.schemas.users import UserCreate, UserUpdate
from app.utils.password import get_password_hash, verify_password


class UserController(CRUDBase[User, UserCreate, UserUpdate]):
    """用户管理控制器（基于 SQLAlchemy 2.0 AsyncSession）。"""

    def __init__(self) -> None:
        super().__init__(model=User)

    async def get_by_email(self, session: AsyncSession, email: str) -> Optional[User]:
        """按邮箱查询单个用户。"""
        return await session.scalar(select(self.model).where(self.model.email == email))

    async def get_by_username(self, session: AsyncSession, username: str) -> Optional[User]:
        """按用户名查询单个用户。"""
        return await session.scalar(select(self.model).where(self.model.username == username))

    async def create_user(self, session: AsyncSession, obj_in: UserCreate) -> User:
        """创建用户并对其明文密码执行 Argon2 哈希。"""
        obj_data = obj_in.model_dump(exclude={"role_ids"})
        obj_data["password"] = get_password_hash(password=obj_in.password)
        return await self.create(session, obj_data)

    async def update(
        self,
        session: AsyncSession,
        id: int,
        obj_in: UserUpdate | dict[str, Any],
    ) -> User:
        """更新用户基础字段（自动剔除不属于 User 表的 role_ids 字段）。"""
        update_data: dict[str, Any]
        if isinstance(obj_in, UserUpdate):
            update_data = obj_in.model_dump(exclude_unset=True, exclude={"id", "role_ids"})
        else:
            update_data = {k: v for k, v in obj_in.items() if k not in {"id", "role_ids"}}
        return await super().update(session, id, update_data)

    async def update_last_login(self, session: AsyncSession, id: int) -> None:
        """更新用户最后登录时间并立即提交事务。"""
        user = await self.get(session, id)
        user.last_login = datetime.now(timezone.utc)
        await session.commit()

    async def authenticate(self, session: AsyncSession, credentials: CredentialsSchema) -> User:
        """校验用户名、密码与激活状态，失败抛出 HTTPException(400)。"""
        user = await self.get_by_username(session, credentials.username)
        if not user:
            raise HTTPException(status_code=400, detail="无效的用户名")
        if not user.password or not verify_password(credentials.password, user.password):
            raise HTTPException(status_code=400, detail="密码错误!")
        if not user.is_active:
            raise HTTPException(status_code=400, detail="用户已被禁用")
        return user

    async def update_roles(self, session: AsyncSession, user: User, role_ids: list[int]) -> None:
        """校验角色 ID 存在性并全量替换用户关联角色。"""
        unique_role_ids = list(dict.fromkeys(role_ids))
        if unique_role_ids:
            roles = list((await session.scalars(select(Role).where(Role.id.in_(unique_role_ids)))).all())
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

    async def reset_password(self, session: AsyncSession, user_id: int) -> None:
        """重置非超级管理员密码为默认密码 123456。"""
        user_obj = await self.get(session, user_id)
        if user_obj.is_superuser:
            raise HTTPException(status_code=403, detail="不允许重置超级管理员密码")
        user_obj.password = get_password_hash(password="123456")
        await session.flush()


user_controller = UserController()
