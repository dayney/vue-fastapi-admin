from dataclasses import dataclass
from typing import Any

from sqlalchemy import false, inspect, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.cache import local_cache
from app.core.exceptions import NotFoundError
from app.models.admin import Api, DeptClosure, Menu, Role, User, user_role
from app.models.enums import CommonStatus, DataScope

PERMISSION_CACHE_NAMESPACE = "rbac_permissions"
_PERMISSION_CACHE_TTL_SECONDS = 300.0


@dataclass(frozen=True, slots=True)
class DataScopeResult:
    """解析后的用户数据权限范围结果。"""

    is_all: bool
    dept_ids: set[int]
    include_self: bool


def invalidate_permission_cache() -> int:
    """使全部用户接口权限缓存立即失效。"""
    return local_cache.invalidate(PERMISSION_CACHE_NAMESPACE)


async def get_user_effective_apis(session: AsyncSession, user_id: int) -> set[tuple[str, str]]:
    """
    计算指定用户的有效后端 API 权限集合：
    role_api ∪ (role_menu -> menu_api) ∪ public_apis(Api.is_public == True)。
    结果按用户维度写入进程内命名空间缓存，变更角色/菜单接口绑定时通过 invalidate_permission_cache 失效。
    """
    cache_key = str(user_id)
    cached = local_cache.get(PERMISSION_CACHE_NAMESPACE, cache_key)
    if cached is not None:
        return set(cached)

    stmt = (
        select(User)
        .options(
            selectinload(User.roles).selectinload(Role.apis),
            selectinload(User.roles).selectinload(Role.menus).selectinload(Menu.apis),
        )
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = await session.scalar(stmt)
    if user is None:
        raise NotFoundError(f"User(id={user_id}) 不存在")

    public_rows = (await session.execute(select(Api.method, Api.path).where(Api.is_public.is_(True)))).all()
    effective_apis: set[tuple[str, str]] = {(row[0], row[1]) for row in public_rows}

    for role in user.roles:
        if role.deleted_at is not None or role.status != CommonStatus.NORMAL.value:
            continue
        for api in role.apis:
            effective_apis.add((api.method, api.path))
        for menu in role.menus:
            if menu.status == CommonStatus.NORMAL.value:
                for api in menu.apis:
                    effective_apis.add((api.method, api.path))

    local_cache.set(
        PERMISSION_CACHE_NAMESPACE,
        cache_key,
        frozenset(effective_apis),
        ttl_seconds=_PERMISSION_CACHE_TTL_SECONDS,
    )
    return effective_apis


async def _get_active_roles(session: AsyncSession, user: User) -> list[Role]:
    """获取用户关联的未删除且处于启用状态的角色列表（避免对未预加载关系触发懒加载）。"""
    if "roles" in inspect(user).unloaded:
        stmt = (
            select(Role)
            .join(user_role, Role.id == user_role.c.role_id)
            .where(
                user_role.c.user_id == user.id,
                Role.deleted_at.is_(None),
                Role.status == CommonStatus.NORMAL.value,
            )
        )
        return list((await session.scalars(stmt)).all())

    return [role for role in user.roles if role.deleted_at is None and role.status == CommonStatus.NORMAL.value]


async def resolve_data_scope(session: AsyncSession, user: User) -> DataScopeResult:
    """结合当前用户启用角色与 DeptClosure 闭包表计算多角色并集数据权限范围。"""
    if user.is_superuser:
        return DataScopeResult(is_all=True, dept_ids=set(), include_self=False)

    active_roles = await _get_active_roles(session, user)
    if any(role.data_scope == DataScope.ALL.value for role in active_roles):
        return DataScopeResult(is_all=True, dept_ids=set(), include_self=False)

    dept_ids: set[int] = set()
    include_self = False
    has_dept_and_child = False

    for role in active_roles:
        scope = role.data_scope
        if scope == DataScope.DEPT_AND_CHILD.value:
            has_dept_and_child = True
        elif scope == DataScope.DEPT.value:
            if user.dept_id is not None:
                dept_ids.add(user.dept_id)
        elif scope == DataScope.CUSTOM.value:
            if role.data_scope_dept_ids:
                dept_ids.update(int(dept_id) for dept_id in role.data_scope_dept_ids)
        elif scope == DataScope.SELF.value:
            include_self = True

    if has_dept_and_child and user.dept_id is not None:
        descendants = (
            await session.scalars(select(DeptClosure.descendant).where(DeptClosure.ancestor == user.dept_id))
        ).all()
        dept_ids.update(int(dept_id) for dept_id in descendants)
        dept_ids.add(user.dept_id)

    return DataScopeResult(is_all=False, dept_ids=dept_ids, include_self=include_self)


async def get_accessible_dept_ids(session: AsyncSession, user: User) -> set[int] | None:
    """
    返回当前用户可访问的部门 ID 集合：
    - 返回 None 表示全部部门不限制（超级管理员或包含 ALL 数据范围角色）；
    - 返回 set[int] 表示受限的可访问部门 ID 集合（仅本人或无角色时为空集合）。
    """
    scope = await resolve_data_scope(session, user)
    if scope.is_all:
        return None
    return scope.dept_ids


async def build_data_scope_filter(
    session: AsyncSession,
    user: User,
    *,
    dept_col: Any = None,
    user_col: Any = None,
) -> list[Any]:
    """
    构建可直接注入查询 where_clauses 的 SQLAlchemy 数据权限过滤条件列表：
    - 不限制时返回 []；
    - 多角色范围自动按 OR 取并集（dept_col IN (...) OR user_col == user.id）；
    - 无任何可访问范围时返回 [false()]，确保 Fail-Closed 隔离。
    """
    scope = await resolve_data_scope(session, user)
    if scope.is_all:
        return []

    if dept_col is None and user_col is None:
        raise ValueError("build_data_scope_filter 至少需要提供 dept_col 或 user_col")

    or_clauses: list[Any] = []
    if dept_col is not None and scope.dept_ids:
        or_clauses.append(dept_col.in_(sorted(scope.dept_ids)))
    if scope.include_self and user_col is not None:
        or_clauses.append(user_col == user.id)

    if not or_clauses:
        return [false()]
    if len(or_clauses) == 1:
        return [or_clauses[0]]
    return [or_(*or_clauses)]
