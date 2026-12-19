from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import Menu
from app.models.enums import CommonStatus, MenuType


@dataclass(frozen=True, slots=True)
class PageSeedSpec:
    """系统默认页面菜单种子规格。"""

    key: str
    name: str
    path: str
    sort: int
    icon: str
    component: str
    component_name: str


@dataclass(frozen=True, slots=True)
class ControlSeedSpec:
    """系统默认页面按钮/页签控件种子规格。"""

    page_key: str
    menu_type: MenuType
    name: str
    perms: str
    sort: int


# 系统管理目录下的 19 个默认页面菜单定义
SYSTEM_PAGES: tuple[PageSeedSpec, ...] = (
    PageSeedSpec(
        key="user",
        name="用户管理",
        path="user",
        sort=1,
        icon="material-symbols:person-outline-rounded",
        component="/system/user",
        component_name="SystemUser",
    ),
    PageSeedSpec(
        key="dept",
        name="部门管理",
        path="dept",
        sort=2,
        icon="mingcute:department-line",
        component="/system/dept",
        component_name="SystemDept",
    ),
    PageSeedSpec(
        key="post",
        name="岗位管理",
        path="post",
        sort=3,
        icon="carbon:badge",
        component="/system/post",
        component_name="SystemPost",
    ),
    PageSeedSpec(
        key="role",
        name="角色管理",
        path="role",
        sort=4,
        icon="carbon:user-role",
        component="/system/role",
        component_name="SystemRole",
    ),
    PageSeedSpec(
        key="menu",
        name="菜单管理",
        path="menu",
        sort=5,
        icon="material-symbols:list-alt-outline",
        component="/system/menu",
        component_name="SystemMenu",
    ),
    PageSeedSpec(
        key="api",
        name="API管理",
        path="api",
        sort=6,
        icon="ant-design:api-outlined",
        component="/system/api",
        component_name="SystemApi",
    ),
    PageSeedSpec(
        key="dict",
        name="数据字典",
        path="dict",
        sort=7,
        icon="carbon:book",
        component="/system/dict",
        component_name="SystemDict",
    ),
    PageSeedSpec(
        key="config",
        name="参数配置",
        path="config",
        sort=8,
        icon="carbon:settings-adjust",
        component="/system/config",
        component_name="SystemConfig",
    ),
    PageSeedSpec(
        key="site",
        name="站点配置",
        path="site",
        sort=9,
        icon="carbon:application-web",
        component="/system/site",
        component_name="SystemSite",
    ),
    PageSeedSpec(
        key="file",
        name="文件管理",
        path="file",
        sort=10,
        icon="carbon:document",
        component="/system/file",
        component_name="SystemFile",
    ),
    PageSeedSpec(
        key="notice",
        name="通知公告",
        path="notice",
        sort=11,
        icon="carbon:bullhorn",
        component="/system/notice",
        component_name="SystemNotice",
    ),
    PageSeedSpec(
        key="job",
        name="定时任务",
        path="job",
        sort=12,
        icon="carbon:time",
        component="/system/job",
        component_name="SystemJob",
    ),
    PageSeedSpec(
        key="backup",
        name="数据库备份",
        path="backup",
        sort=13,
        icon="carbon:data-backup",
        component="/system/backup",
        component_name="SystemBackup",
    ),
    PageSeedSpec(
        key="online",
        name="在线用户",
        path="online",
        sort=14,
        icon="carbon:user-online",
        component="/system/online",
        component_name="SystemOnline",
    ),
    PageSeedSpec(
        key="monitor",
        name="服务监控",
        path="monitor",
        sort=15,
        icon="carbon:activity",
        component="/system/monitor",
        component_name="SystemMonitor",
    ),
    PageSeedSpec(
        key="loginlog",
        name="登录日志",
        path="loginlog",
        sort=16,
        icon="carbon:login",
        component="/system/loginlog",
        component_name="SystemLoginLog",
    ),
    PageSeedSpec(
        key="operatelog",
        name="操作日志",
        path="operatelog",
        sort=17,
        icon="carbon:catalog",
        component="/system/operatelog",
        component_name="SystemOperateLog",
    ),
    PageSeedSpec(
        key="auditlog",
        name="审计日志",
        path="auditlog",
        sort=18,
        icon="ph:clipboard-text-bold",
        component="/system/auditlog",
        component_name="SystemAuditLog",
    ),
    PageSeedSpec(
        key="errorlog",
        name="异常日志",
        path="errorlog",
        sort=19,
        icon="carbon:warning-alt",
        component="/system/errorlog",
        component_name="SystemErrorLog",
    ),
    PageSeedSpec(
        key="ai-model",
        name="AI模型管理",
        path="ai-model",
        sort=20,
        icon="carbon:machine-learning-model",
        component="/system/ai-model",
        component_name="SystemAiModel",
    ),
    PageSeedSpec(
        key="ai-analytics",
        name="AI用量统计",
        path="ai-analytics",
        sort=21,
        icon="carbon:analytics",
        component="/system/ai-analytics",
        component_name="SystemAiAnalytics",
    ),
)

# 各系统页面下的默认 button 与 tab 控件定义
DEFAULT_PAGE_CONTROLS: tuple[ControlSeedSpec, ...] = (
    # 用户管理
    ControlSeedSpec("user", MenuType.BUTTON, "新增用户", "system:user:create", 1),
    ControlSeedSpec("user", MenuType.BUTTON, "编辑用户", "system:user:update", 2),
    ControlSeedSpec("user", MenuType.BUTTON, "删除用户", "system:user:delete", 3),
    ControlSeedSpec("user", MenuType.BUTTON, "重置密码", "system:user:reset_password", 4),
    ControlSeedSpec("user", MenuType.BUTTON, "导入用户", "system:user:import", 5),
    ControlSeedSpec("user", MenuType.BUTTON, "导出用户", "system:user:export", 6),
    ControlSeedSpec("user", MenuType.BUTTON, "查看用户敏感明文", "system:user:sensitive", 7),
    # 部门管理
    ControlSeedSpec("dept", MenuType.BUTTON, "新增部门", "system:dept:create", 1),
    ControlSeedSpec("dept", MenuType.BUTTON, "编辑部门", "system:dept:update", 2),
    ControlSeedSpec("dept", MenuType.BUTTON, "删除部门", "system:dept:delete", 3),
    # 岗位管理
    ControlSeedSpec("post", MenuType.BUTTON, "新增岗位", "system:post:create", 1),
    ControlSeedSpec("post", MenuType.BUTTON, "编辑岗位", "system:post:update", 2),
    ControlSeedSpec("post", MenuType.BUTTON, "删除岗位", "system:post:delete", 3),
    ControlSeedSpec("post", MenuType.BUTTON, "导出岗位", "system:post:export", 4),
    # 角色管理
    ControlSeedSpec("role", MenuType.BUTTON, "新增角色", "system:role:create", 1),
    ControlSeedSpec("role", MenuType.BUTTON, "编辑角色", "system:role:update", 2),
    ControlSeedSpec("role", MenuType.BUTTON, "删除角色", "system:role:delete", 3),
    ControlSeedSpec("role", MenuType.BUTTON, "设置权限", "system:role:authorize", 4),
    ControlSeedSpec("role", MenuType.TAB, "菜单权限页签", "system:role:tab:menu", 5),
    ControlSeedSpec("role", MenuType.TAB, "接口权限页签", "system:role:tab:api", 6),
    # 菜单管理
    ControlSeedSpec("menu", MenuType.BUTTON, "新增菜单", "system:menu:create", 1),
    ControlSeedSpec("menu", MenuType.BUTTON, "编辑菜单", "system:menu:update", 2),
    ControlSeedSpec("menu", MenuType.BUTTON, "删除菜单", "system:menu:delete", 3),
    # API 管理
    ControlSeedSpec("api", MenuType.BUTTON, "新增API", "system:api:create", 1),
    ControlSeedSpec("api", MenuType.BUTTON, "编辑API", "system:api:update", 2),
    ControlSeedSpec("api", MenuType.BUTTON, "删除API", "system:api:delete", 3),
    ControlSeedSpec("api", MenuType.BUTTON, "刷新API", "system:api:refresh", 4),
    # 数据字典
    ControlSeedSpec("dict", MenuType.BUTTON, "新增字典", "system:dict:create", 1),
    ControlSeedSpec("dict", MenuType.BUTTON, "编辑字典", "system:dict:update", 2),
    ControlSeedSpec("dict", MenuType.BUTTON, "删除字典", "system:dict:delete", 3),
    ControlSeedSpec("dict", MenuType.BUTTON, "刷新字典缓存", "system:dict:refresh", 4),
    ControlSeedSpec("dict", MenuType.BUTTON, "导出字典", "system:dict:export", 5),
    # 参数配置
    ControlSeedSpec("config", MenuType.BUTTON, "新增参数", "system:config:create", 1),
    ControlSeedSpec("config", MenuType.BUTTON, "编辑参数", "system:config:update", 2),
    ControlSeedSpec("config", MenuType.BUTTON, "删除参数", "system:config:delete", 3),
    ControlSeedSpec("config", MenuType.BUTTON, "刷新参数缓存", "system:config:refresh", 4),
    # 站点配置
    ControlSeedSpec("site", MenuType.BUTTON, "保存站点配置", "system:site:update", 1),
    # 文件管理
    ControlSeedSpec("file", MenuType.BUTTON, "上传文件", "system:file:upload", 1),
    ControlSeedSpec("file", MenuType.BUTTON, "下载文件", "system:file:download", 2),
    ControlSeedSpec("file", MenuType.BUTTON, "删除文件", "system:file:delete", 3),
    # 通知公告
    ControlSeedSpec("notice", MenuType.BUTTON, "新增公告", "system:notice:create", 1),
    ControlSeedSpec("notice", MenuType.BUTTON, "编辑公告", "system:notice:update", 2),
    ControlSeedSpec("notice", MenuType.BUTTON, "删除公告", "system:notice:delete", 3),
    ControlSeedSpec("notice", MenuType.BUTTON, "发布公告", "system:notice:publish", 4),
    # 定时任务
    ControlSeedSpec("job", MenuType.BUTTON, "新增任务", "system:job:create", 1),
    ControlSeedSpec("job", MenuType.BUTTON, "编辑任务", "system:job:update", 2),
    ControlSeedSpec("job", MenuType.BUTTON, "删除任务", "system:job:delete", 3),
    ControlSeedSpec("job", MenuType.BUTTON, "立即执行任务", "system:job:run", 4),
    # 数据库备份
    ControlSeedSpec("backup", MenuType.BUTTON, "立即备份", "system:backup:create", 1),
    ControlSeedSpec("backup", MenuType.BUTTON, "下载备份", "system:backup:download", 2),
    ControlSeedSpec("backup", MenuType.BUTTON, "删除备份", "system:backup:delete", 3),
    # 在线用户
    ControlSeedSpec("online", MenuType.BUTTON, "强退用户", "system:online:force_logout", 1),
    # 服务监控
    ControlSeedSpec("monitor", MenuType.BUTTON, "查看监控详情", "system:monitor:query", 1),
    # 登录日志
    ControlSeedSpec("loginlog", MenuType.BUTTON, "导出登录日志", "system:loginlog:export", 1),
    ControlSeedSpec("loginlog", MenuType.BUTTON, "删除登录日志", "system:loginlog:delete", 2),
    # 操作日志
    ControlSeedSpec("operatelog", MenuType.BUTTON, "导出操作日志", "system:operatelog:export", 1),
    ControlSeedSpec("operatelog", MenuType.BUTTON, "删除操作日志", "system:operatelog:delete", 2),
    # 异常日志
    ControlSeedSpec("errorlog", MenuType.BUTTON, "处理异常日志", "system:errorlog:process", 1),
    ControlSeedSpec("errorlog", MenuType.BUTTON, "导出异常日志", "system:errorlog:export", 2),
    # AI 模型管理
    ControlSeedSpec("ai-model", MenuType.BUTTON, "查看AI模型", "system:ai_model:list", 1),
    ControlSeedSpec("ai-model", MenuType.BUTTON, "新增AI模型", "system:ai_model:create", 2),
    ControlSeedSpec("ai-model", MenuType.BUTTON, "编辑AI模型", "system:ai_model:update", 3),
    ControlSeedSpec("ai-model", MenuType.BUTTON, "删除AI模型", "system:ai_model:delete", 4),
    ControlSeedSpec("ai-model", MenuType.BUTTON, "测试AI模型连通性", "system:ai_model:test", 5),
    # AI 用量统计
    ControlSeedSpec("ai-analytics", MenuType.BUTTON, "查看AI用量统计", "system:ai_analytics:view", 1),
    ControlSeedSpec("ai-analytics", MenuType.BUTTON, "导出AI用量统计", "system:ai_analytics:export", 2),
)


async def seed_initial_menus(session: AsyncSession) -> bool:
    """
    仅当 menu 表完全为空时写入默认目录、19 个系统页面与控件。
    返回 True 表示执行了初始化写入，False 表示表已有数据并跳过（杜绝已删菜单复活）。
    """
    existing_menu_id = await session.scalar(select(Menu.id).limit(1))
    if existing_menu_id is not None:
        return False

    parent_menu = Menu(
        menu_type=MenuType.CATALOG.value,
        name="系统管理",
        path="/system",
        sort=1,
        parent_id=0,
        status=CommonStatus.NORMAL.value,
        icon="carbon:gui-management",
        is_hidden=False,
        component="Layout",
        component_name="SystemLayout",
        keepalive=False,
        always_show=True,
        is_builtin=True,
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
            sort=spec.sort,
            parent_id=parent_menu.id,
            status=CommonStatus.NORMAL.value,
            icon=spec.icon,
            is_hidden=False,
            component=spec.component,
            component_name=spec.component_name,
            keepalive=False,
            is_builtin=True,
        )
        pages.append(page_obj)
        page_map[spec.key] = page_obj
    session.add_all(pages)
    await session.flush()

    top_menu = Menu(
        menu_type=MenuType.MENU.value,
        name="一级菜单",
        path="/top-menu",
        sort=2,
        parent_id=0,
        status=CommonStatus.NORMAL.value,
        icon="material-symbols:featured-play-list-outline",
        is_hidden=False,
        component="/top-menu",
        component_name="TopMenu",
        keepalive=False,
        is_builtin=False,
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
            status=CommonStatus.NORMAL.value,
            is_hidden=False,
            keepalive=False,
            is_builtin=True,
            redirect=None,
            parent_id=page_map[spec.page_key].id,
            sort=spec.sort,
        )
        for spec in DEFAULT_PAGE_CONTROLS
    ]
    session.add_all(controls)
    await session.flush()
    return True


async def sync_system_menus(session: AsyncSession) -> dict[str, int]:
    """
    增量同步【系统管理】目录、19 个系统页面与默认页面控件（绝不覆盖用户自定义名称）。
    返回 {"pages_added": 新增页面数, "controls_added": 新增控件数}。
    """
    parent_menu = await session.scalar(
        select(Menu).where(Menu.path == "/system", Menu.menu_type == MenuType.CATALOG.value).limit(1)
    )
    if parent_menu is None:
        parent_menu = Menu(
            menu_type=MenuType.CATALOG.value,
            name="系统管理",
            path="/system",
            sort=1,
            parent_id=0,
            status=CommonStatus.NORMAL.value,
            icon="carbon:gui-management",
            is_hidden=False,
            component="Layout",
            component_name="SystemLayout",
            keepalive=False,
            always_show=True,
            is_builtin=True,
            redirect="/system/user",
        )
        session.add(parent_menu)
        await session.flush()
    else:
        parent_menu.is_builtin = True
        parent_menu.always_show = True
        parent_menu.status = CommonStatus.NORMAL.value
        await session.flush()

    page_map: dict[str, Menu] = {}
    pages_added = 0
    for spec in SYSTEM_PAGES:
        existing_page = await session.scalar(
            select(Menu)
            .where(
                or_(
                    (Menu.parent_id == parent_menu.id) & (Menu.path == spec.path),
                    Menu.component == spec.component,
                )
            )
            .limit(1)
        )
        if existing_page is not None:
            if not existing_page.component_name:
                existing_page.component_name = spec.component_name
            existing_page.sort = spec.sort
            existing_page.is_builtin = True
            page_map[spec.key] = existing_page
        else:
            page_obj = Menu(
                menu_type=MenuType.MENU.value,
                name=spec.name,
                path=spec.path,
                sort=spec.sort,
                parent_id=parent_menu.id,
                status=CommonStatus.NORMAL.value,
                icon=spec.icon,
                is_hidden=False,
                component=spec.component,
                component_name=spec.component_name,
                keepalive=False,
                is_builtin=True,
            )
            session.add(page_obj)
            page_map[spec.key] = page_obj
            pages_added += 1

    await session.flush()

    existing_perms = {
        perm for perm in (await session.scalars(select(Menu.perms).where(Menu.perms.is_not(None)))).all() if perm
    }
    new_controls: list[Menu] = []
    for spec in DEFAULT_PAGE_CONTROLS:
        if spec.perms in existing_perms:
            continue
        new_controls.append(
            Menu(
                menu_type=spec.menu_type.value,
                name=spec.name,
                perms=spec.perms,
                path="",
                component="",
                status=CommonStatus.NORMAL.value,
                is_hidden=False,
                keepalive=False,
                is_builtin=True,
                redirect=None,
                parent_id=page_map[spec.page_key].id,
                sort=spec.sort,
            )
        )
        existing_perms.add(spec.perms)

    if new_controls:
        session.add_all(new_controls)
    await session.flush()
    return {"pages_added": pages_added, "controls_added": len(new_controls)}
