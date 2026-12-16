from typing import Any

from fastapi import FastAPI
from fastapi.middleware import Middleware
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import api_router
from app.controllers.api import api_controller
from app.controllers.user import user_controller
from app.core import database
from app.core.exceptions import register_exception_handlers
from app.models.admin import Api, Menu, Role, User
from app.schemas.menus import MenuType
from app.schemas.users import UserCreate
from app.settings.config import settings

from .middlewares import BackGroundTaskMiddleware, HttpAuditLogMiddleware

# 系统管理目录下的默认页面菜单定义
SYSTEM_PAGES: tuple[dict[str, Any], ...] = (
    {
        "key": "user",
        "name": "用户管理",
        "path": "user",
        "order": 1,
        "icon": "material-symbols:person-outline-rounded",
        "component": "/system/user",
    },
    {
        "key": "role",
        "name": "角色管理",
        "path": "role",
        "order": 2,
        "icon": "carbon:user-role",
        "component": "/system/role",
    },
    {
        "key": "menu",
        "name": "菜单管理",
        "path": "menu",
        "order": 3,
        "icon": "material-symbols:list-alt-outline",
        "component": "/system/menu",
    },
    {
        "key": "api",
        "name": "API管理",
        "path": "api",
        "order": 4,
        "icon": "ant-design:api-outlined",
        "component": "/system/api",
    },
    {
        "key": "dept",
        "name": "部门管理",
        "path": "dept",
        "order": 5,
        "icon": "mingcute:department-line",
        "component": "/system/dept",
    },
    {
        "key": "auditlog",
        "name": "审计日志",
        "path": "auditlog",
        "order": 6,
        "icon": "ph:clipboard-text-bold",
        "component": "/system/auditlog",
    },
)

# 各系统页面下的 18 个默认 button 与「角色管理」2 个示范 tab 控件定义
DEFAULT_PAGE_CONTROLS: tuple[tuple[str, MenuType, str, str, int], ...] = (
    # 用户管理（4 个 button）
    ("user", MenuType.BUTTON, "新增用户", "system:user:create", 1),
    ("user", MenuType.BUTTON, "编辑用户", "system:user:update", 2),
    ("user", MenuType.BUTTON, "删除用户", "system:user:delete", 3),
    ("user", MenuType.BUTTON, "重置密码", "system:user:reset_password", 4),
    # 角色管理（4 个 button + 2 个 tab）
    ("role", MenuType.BUTTON, "新增角色", "system:role:create", 1),
    ("role", MenuType.BUTTON, "编辑角色", "system:role:update", 2),
    ("role", MenuType.BUTTON, "删除角色", "system:role:delete", 3),
    ("role", MenuType.BUTTON, "设置权限", "system:role:authorize", 4),
    ("role", MenuType.TAB, "菜单权限页签", "system:role:tab:menu", 5),
    ("role", MenuType.TAB, "接口权限页签", "system:role:tab:api", 6),
    # 菜单管理（3 个 button）
    ("menu", MenuType.BUTTON, "新增菜单", "system:menu:create", 1),
    ("menu", MenuType.BUTTON, "编辑菜单", "system:menu:update", 2),
    ("menu", MenuType.BUTTON, "删除菜单", "system:menu:delete", 3),
    # API 管理（4 个 button）
    ("api", MenuType.BUTTON, "新增API", "system:api:create", 1),
    ("api", MenuType.BUTTON, "编辑API", "system:api:update", 2),
    ("api", MenuType.BUTTON, "删除API", "system:api:delete", 3),
    ("api", MenuType.BUTTON, "刷新API", "system:api:refresh", 4),
    # 部门管理（3 个 button）
    ("dept", MenuType.BUTTON, "新增部门", "system:dept:create", 1),
    ("dept", MenuType.BUTTON, "编辑部门", "system:dept:update", 2),
    ("dept", MenuType.BUTTON, "删除部门", "system:dept:delete", 3),
)


def make_middlewares() -> list[Middleware]:
    """构建应用全局中间件列表。"""
    middleware = [
        Middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
            allow_methods=settings.CORS_ALLOW_METHODS,
            allow_headers=settings.CORS_ALLOW_HEADERS,
        ),
        Middleware(BackGroundTaskMiddleware),
        Middleware(
            HttpAuditLogMiddleware,
            methods=["GET", "POST", "PUT", "DELETE"],
            exclude_paths=[
                "/api/v1/base/access_token",
                "/docs",
                "/openapi.json",
            ],
        ),
    ]
    return middleware


def register_exceptions(app: FastAPI) -> None:
    """注册全局异常处理器。"""
    register_exception_handlers(app)


def register_routers(app: FastAPI, prefix: str = "/api") -> None:
    """挂载应用路由。"""
    app.include_router(api_router, prefix=prefix)


async def init_superuser(session: AsyncSession) -> None:
    """若系统尚无用户，则幂等初始化默认超级管理员账号。"""
    existing_user_id = await session.scalar(select(User.id).limit(1))
    if existing_user_id is None:
        await user_controller.create_user(
            session,
            UserCreate(
                username="admin",
                email="admin@admin.com",
                password="123456",
                is_active=True,
                is_superuser=True,
            ),
        )


async def init_menus(session: AsyncSession) -> None:
    """幂等初始化系统目录、页面、一级菜单及默认按钮/页签控件。"""
    parent_menu = await session.scalar(
        select(Menu).where(
            Menu.parent_id == 0,
            Menu.path == "/system",
            Menu.menu_type == MenuType.CATALOG.value,
        )
    )
    if parent_menu is None:
        parent_menu = Menu(
            menu_type=MenuType.CATALOG.value,
            name="系统管理",
            path="/system",
            order=1,
            parent_id=0,
            icon="carbon:gui-management",
            is_hidden=False,
            component="Layout",
            keepalive=False,
            redirect="/system/user",
        )
        session.add(parent_menu)
        await session.flush()

    existing_pages = list(
        (
            await session.scalars(
                select(Menu).where(
                    Menu.parent_id == parent_menu.id,
                    Menu.menu_type == MenuType.MENU.value,
                )
            )
        ).all()
    )
    existing_page_by_path = {page.path: page for page in existing_pages}

    page_map: dict[str, Menu] = {}
    new_pages: list[Menu] = []
    for spec in SYSTEM_PAGES:
        page_obj = existing_page_by_path.get(spec["path"])
        if page_obj is None:
            page_obj = Menu(
                menu_type=MenuType.MENU.value,
                name=spec["name"],
                path=spec["path"],
                order=spec["order"],
                parent_id=parent_menu.id,
                icon=spec["icon"],
                is_hidden=False,
                component=spec["component"],
                keepalive=False,
            )
            new_pages.append(page_obj)
        page_map[spec["key"]] = page_obj
    if new_pages:
        session.add_all(new_pages)
        await session.flush()

    top_menu = await session.scalar(
        select(Menu).where(
            Menu.parent_id == 0,
            Menu.path == "/top-menu",
            Menu.menu_type == MenuType.MENU.value,
        )
    )
    if top_menu is None:
        session.add(
            Menu(
                menu_type=MenuType.MENU.value,
                name="一级菜单",
                path="/top-menu",
                order=2,
                parent_id=0,
                icon="material-symbols:featured-play-list-outline",
                is_hidden=False,
                component="/top-menu",
                keepalive=False,
                redirect="",
            )
        )
        await session.flush()

    all_control_perms = [item[3] for item in DEFAULT_PAGE_CONTROLS]
    existing_perms = set((await session.scalars(select(Menu.perms).where(Menu.perms.in_(all_control_perms)))).all())

    new_controls: list[Menu] = []
    for page_key, menu_type, name, perms, order in DEFAULT_PAGE_CONTROLS:
        if perms in existing_perms:
            continue
        new_controls.append(
            Menu(
                menu_type=menu_type.value,
                name=name,
                perms=perms,
                path="",
                component="",
                is_hidden=False,
                keepalive=False,
                redirect=None,
                parent_id=page_map[page_key].id,
                order=order,
            )
        )
    if new_controls:
        session.add_all(new_controls)
        await session.flush()


async def init_apis(session: AsyncSession) -> None:
    """若系统尚无 API 记录，则扫描路由初始化接口权限表。"""
    existing_api_id = await session.scalar(select(Api.id).limit(1))
    if existing_api_id is None:
        await api_controller.refresh_api(session)


async def init_roles(session: AsyncSession) -> None:
    """若系统尚无角色，则初始化管理员与普通用户默认角色权限。"""
    existing_role_id = await session.scalar(select(Role.id).limit(1))
    if existing_role_id is None:
        all_apis = list((await session.scalars(select(Api))).all())
        all_menus = list((await session.scalars(select(Menu))).all())

        # 普通用户仅授予目录与页面级菜单及只读/基础模块 API，严禁默认绑定任何 button 或 tab
        page_menus = [menu for menu in all_menus if menu.menu_type in (MenuType.CATALOG.value, MenuType.MENU.value)]
        basic_apis = [api for api in all_apis if api.method == "GET" or api.tags == "基础模块"]

        admin_role = Role(
            name="管理员",
            desc="管理员角色",
            menus=all_menus,
            apis=all_apis,
        )
        user_role = Role(
            name="普通用户",
            desc="普通用户角色",
            menus=page_menus,
            apis=basic_apis,
        )
        session.add_all([admin_role, user_role])
        await session.flush()


async def init_data() -> None:
    """应用启动时在独立异步会话中幂等执行初始数据填充并提交。"""
    async with database.AsyncSessionLocal() as session:
        await init_superuser(session)
        await init_menus(session)
        await init_apis(session)
        await init_roles(session)
        await session.commit()
