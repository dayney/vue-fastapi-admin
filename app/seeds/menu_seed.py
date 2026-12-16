from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import Menu
from app.schemas.menus import MenuType


@dataclass(frozen=True, slots=True)
class PageSeedSpec:
    """系统默认页面菜单种子规格。"""

    key: str
    name: str
    path: str
    order: int
    icon: str
    component: str


@dataclass(frozen=True, slots=True)
class ControlSeedSpec:
    """系统默认页面按钮/页签控件种子规格。"""

    page_key: str
    menu_type: MenuType
    name: str
    perms: str
    order: int


# 系统管理目录下的默认页面菜单定义
SYSTEM_PAGES: tuple[PageSeedSpec, ...] = (
    PageSeedSpec(
        key="user",
        name="用户管理",
        path="user",
        order=1,
        icon="material-symbols:person-outline-rounded",
        component="/system/user",
    ),
    PageSeedSpec(
        key="role",
        name="角色管理",
        path="role",
        order=2,
        icon="carbon:user-role",
        component="/system/role",
    ),
    PageSeedSpec(
        key="menu",
        name="菜单管理",
        path="menu",
        order=3,
        icon="material-symbols:list-alt-outline",
        component="/system/menu",
    ),
    PageSeedSpec(
        key="api",
        name="API管理",
        path="api",
        order=4,
        icon="ant-design:api-outlined",
        component="/system/api",
    ),
    PageSeedSpec(
        key="dept",
        name="部门管理",
        path="dept",
        order=5,
        icon="mingcute:department-line",
        component="/system/dept",
    ),
    PageSeedSpec(
        key="auditlog",
        name="审计日志",
        path="auditlog",
        order=6,
        icon="ph:clipboard-text-bold",
        component="/system/auditlog",
    ),
)

# 各系统页面下的 18 个默认 button 与「角色管理」2 个示范 tab 控件定义
DEFAULT_PAGE_CONTROLS: tuple[ControlSeedSpec, ...] = (
    # 用户管理（4 个 button）
    ControlSeedSpec("user", MenuType.BUTTON, "新增用户", "system:user:create", 1),
    ControlSeedSpec("user", MenuType.BUTTON, "编辑用户", "system:user:update", 2),
    ControlSeedSpec("user", MenuType.BUTTON, "删除用户", "system:user:delete", 3),
    ControlSeedSpec("user", MenuType.BUTTON, "重置密码", "system:user:reset_password", 4),
    # 角色管理（4 个 button + 2 个 tab）
    ControlSeedSpec("role", MenuType.BUTTON, "新增角色", "system:role:create", 1),
    ControlSeedSpec("role", MenuType.BUTTON, "编辑角色", "system:role:update", 2),
    ControlSeedSpec("role", MenuType.BUTTON, "删除角色", "system:role:delete", 3),
    ControlSeedSpec("role", MenuType.BUTTON, "设置权限", "system:role:authorize", 4),
    ControlSeedSpec("role", MenuType.TAB, "菜单权限页签", "system:role:tab:menu", 5),
    ControlSeedSpec("role", MenuType.TAB, "接口权限页签", "system:role:tab:api", 6),
    # 菜单管理（3 个 button）
    ControlSeedSpec("menu", MenuType.BUTTON, "新增菜单", "system:menu:create", 1),
    ControlSeedSpec("menu", MenuType.BUTTON, "编辑菜单", "system:menu:update", 2),
    ControlSeedSpec("menu", MenuType.BUTTON, "删除菜单", "system:menu:delete", 3),
    # API 管理（4 个 button）
    ControlSeedSpec("api", MenuType.BUTTON, "新增API", "system:api:create", 1),
    ControlSeedSpec("api", MenuType.BUTTON, "编辑API", "system:api:update", 2),
    ControlSeedSpec("api", MenuType.BUTTON, "删除API", "system:api:delete", 3),
    ControlSeedSpec("api", MenuType.BUTTON, "刷新API", "system:api:refresh", 4),
    # 部门管理（3 个 button）
    ControlSeedSpec("dept", MenuType.BUTTON, "新增部门", "system:dept:create", 1),
    ControlSeedSpec("dept", MenuType.BUTTON, "编辑部门", "system:dept:update", 2),
    ControlSeedSpec("dept", MenuType.BUTTON, "删除部门", "system:dept:delete", 3),
)


async def seed_initial_menus(session: AsyncSession) -> bool:
    """
    仅当 menu 表完全为空时写入默认目录、页面与控件。
    返回 True 表示执行了初始化写入，False 表示表已有数据并跳过（杜绝已删菜单复活）。
    """
    existing_menu_id = await session.scalar(select(Menu.id).limit(1))
    if existing_menu_id is not None:
        return False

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

    page_map: dict[str, Menu] = {}
    pages: list[Menu] = []
    for spec in SYSTEM_PAGES:
        page_obj = Menu(
            menu_type=MenuType.MENU.value,
            name=spec.name,
            path=spec.path,
            order=spec.order,
            parent_id=parent_menu.id,
            icon=spec.icon,
            is_hidden=False,
            component=spec.component,
            keepalive=False,
        )
        pages.append(page_obj)
        page_map[spec.key] = page_obj
    session.add_all(pages)
    await session.flush()

    top_menu = Menu(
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
    session.add(top_menu)

    controls = [
        Menu(
            menu_type=spec.menu_type.value,
            name=spec.name,
            perms=spec.perms,
            path="",
            component="",
            is_hidden=False,
            keepalive=False,
            redirect=None,
            parent_id=page_map[spec.page_key].id,
            order=spec.order,
        )
        for spec in DEFAULT_PAGE_CONTROLS
    ]
    session.add_all(controls)
    await session.flush()
    return True
