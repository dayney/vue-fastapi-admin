import asyncio
from typing import Optional

from sqlalchemy import select, text, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.api import api_controller
from app.controllers.user import user_controller
from app.core import database
from app.log import logger
from app.models.admin import Api, Menu, Role, User
from app.models.config import SysConfig
from app.models.dict import DictData, DictType
from app.models.enums import (
    BackupStatus,
    CommonStatus,
    ConfigValueType,
    DataScope,
    JobStatus,
    LoginResult,
    LoginType,
    MenuType,
    NoticeType,
    OperateType,
    UserSex,
)
from app.models.job import ScheduledJob
from app.models.notice import NotifyTemplate
from app.schemas.users import UserCreate
from app.seeds.menu_seed import seed_initial_menus
from app.settings.config import settings
from app.utils.password import generate_random_password

BOOTSTRAP_ADVISORY_LOCK_KEY: int = 88420193


async def seed_initial_superuser(session: AsyncSession, admin_password: Optional[str] = None) -> bool:
    """若系统尚无用户，则初始化默认超级管理员账号（绝不硬编码弱口令）。"""
    existing_user_id = await session.scalar(select(User.id).limit(1))
    if existing_user_id is not None:
        return False

    raw_password = admin_password or settings.INITIAL_ADMIN_PASSWORD
    if not raw_password:
        raw_password = generate_random_password(12)
        logger.warning(f"未配置 INITIAL_ADMIN_PASSWORD，已为超级管理员 admin 生成随机初始密码: {raw_password}")

    await user_controller.create_user(
        session,
        UserCreate(
            username="admin",
            nickname="超级管理员",
            email="admin@admin.com",
            password=raw_password,
            status=CommonStatus.NORMAL.value,
            is_superuser=True,
        ),
    )
    return True


async def seed_initial_apis(session: AsyncSession) -> bool:
    """若系统尚无 API 记录，则扫描路由初始化接口权限表，并标记通用登录后公开接口为 is_public=True。"""
    existing_api_id = await session.scalar(select(Api.id).limit(1))
    if existing_api_id is not None:
        return False

    await api_controller.refresh_api(session)
    await session.execute(
        update(Api)
        .where(
            tuple_(Api.method, Api.path).in_(
                [
                    ("GET", "/api/v1/post/all"),
                    ("GET", "/api/v1/monitor/dashboard"),
                ]
            )
        )
        .values(is_public=True)
    )
    await session.flush()
    return True


async def seed_initial_roles(session: AsyncSession) -> bool:
    """若系统尚无角色，则初始化内置管理员与普通用户角色权限。"""
    existing_role_id = await session.scalar(select(Role.id).limit(1))
    if existing_role_id is not None:
        return False

    all_apis = list((await session.scalars(select(Api))).all())
    all_menus = list((await session.scalars(select(Menu))).all())

    # 普通用户仅授予目录与页面级菜单及基础/公开模块 API，严禁默认绑定任何 button/tab 或管理端审计/运维接口
    page_menus = [menu for menu in all_menus if menu.menu_type in (MenuType.CATALOG.value, MenuType.MENU.value)]
    basic_apis = [api for api in all_apis if api.tags == "基础模块" or api.is_public]

    admin_role = Role(
        name="管理员",
        code="admin",
        desc="系统内置超级管理员角色",
        sort=1,
        status=CommonStatus.NORMAL.value,
        data_scope=DataScope.ALL.value,
        is_builtin=True,
        menus=all_menus,
        apis=all_apis,
    )
    user_role = Role(
        name="普通用户",
        code="user",
        desc="系统内置普通用户角色",
        sort=2,
        status=CommonStatus.NORMAL.value,
        data_scope=DataScope.SELF.value,
        is_builtin=True,
        menus=page_menus,
        apis=basic_apis,
    )
    session.add_all([admin_role, user_role])
    await session.flush()
    return True


async def seed_initial_dicts(session: AsyncSession) -> bool:
    """若系统尚无字典类型，则初始化 11 组内置数据字典。"""
    existing_id = await session.scalar(select(DictType.id).limit(1))
    if existing_id is not None:
        return False

    dict_specs: list[tuple[str, str, str, list[tuple[str, str, str, str]]]] = [
        (
            "common_status",
            "通用状态",
            "通用启用/停用状态",
            [
                ("正常", str(CommonStatus.NORMAL.value), "success", "Normal"),
                ("停用", str(CommonStatus.DISABLED.value), "danger", "Disabled"),
            ],
        ),
        (
            "system_user_sex",
            "用户性别",
            "系统用户性别字典",
            [
                ("未知", str(UserSex.UNKNOWN.value), "info", "Unknown"),
                ("男", str(UserSex.MALE.value), "primary", "Male"),
                ("女", str(UserSex.FEMALE.value), "danger", "Female"),
            ],
        ),
        (
            "system_menu_type",
            "菜单类型",
            "菜单与控件资源类型",
            [
                ("目录", MenuType.CATALOG.value, "primary", "Catalog"),
                ("菜单", MenuType.MENU.value, "success", "Menu"),
                ("按钮", MenuType.BUTTON.value, "warning", "Button"),
                ("页签", MenuType.TAB.value, "info", "Tab"),
            ],
        ),
        (
            "system_data_scope",
            "数据权限范围",
            "角色数据范围字典",
            [
                ("全部数据", str(DataScope.ALL.value), "primary", "All Data"),
                ("自定义部门", str(DataScope.CUSTOM.value), "info", "Custom Dept"),
                ("本部门", str(DataScope.DEPT.value), "success", "Current Dept"),
                ("本部门及以下", str(DataScope.DEPT_AND_CHILD.value), "warning", "Dept & Children"),
                ("仅本人", str(DataScope.SELF.value), "danger", "Self Only"),
            ],
        ),
        (
            "system_notice_type",
            "通知公告类型",
            "通知与公告分类",
            [
                ("通知", str(NoticeType.NOTICE.value), "primary", "Notice"),
                ("公告", str(NoticeType.ANNOUNCEMENT.value), "warning", "Announcement"),
            ],
        ),
        (
            "system_login_type",
            "登录日志类型",
            "登录/登出事件类型",
            [
                ("登录", str(LoginType.LOGIN.value), "primary", "Login"),
                ("登出", str(LoginType.LOGOUT.value), "info", "Logout"),
                ("强制下线", str(LoginType.FORCE_LOGOUT.value), "warning", "Force Logout"),
                ("令牌过期", str(LoginType.TOKEN_EXPIRED.value), "danger", "Token Expired"),
            ],
        ),
        (
            "system_login_result",
            "登录结果",
            "登录鉴权结果状态",
            [
                ("成功", str(LoginResult.SUCCESS.value), "success", "Success"),
                ("密码错误", str(LoginResult.BAD_CREDENTIALS.value), "danger", "Bad Credentials"),
                ("账号停用", str(LoginResult.USER_DISABLED.value), "warning", "User Disabled"),
                ("账号锁定", str(LoginResult.USER_LOCKED.value), "danger", "User Locked"),
                ("验证码错误", str(LoginResult.CAPTCHA_ERROR.value), "warning", "Captcha Error"),
                ("账号过期", str(LoginResult.USER_EXPIRED.value), "info", "User Expired"),
                ("维护模式拦截", str(LoginResult.MAINTENANCE.value), "info", "Maintenance Blocked"),
            ],
        ),
        (
            "system_operate_type",
            "业务操作类型",
            "业务操作日志分类",
            [
                ("其他", str(OperateType.OTHER.value), "info", "Other"),
                ("新增", str(OperateType.CREATE.value), "primary", "Create"),
                ("修改", str(OperateType.UPDATE.value), "warning", "Update"),
                ("删除", str(OperateType.DELETE.value), "danger", "Delete"),
                ("导出", str(OperateType.EXPORT.value), "info", "Export"),
                ("导入", str(OperateType.IMPORT.value), "info", "Import"),
                ("授权", str(OperateType.GRANT.value), "success", "Grant"),
                ("强退", str(OperateType.FORCE_LOGOUT.value), "warning", "Force Logout"),
                ("清空", str(OperateType.CLEAN.value), "danger", "Clean"),
            ],
        ),
        (
            "infra_job_status",
            "定时任务状态",
            "任务调度与执行日志状态",
            [
                ("正常", str(JobStatus.NORMAL.value), "success", "Normal"),
                ("暂停", str(JobStatus.PAUSED.value), "warning", "Paused"),
                ("执行中", str(JobStatus.RUNNING.value), "primary", "Running"),
                ("成功", str(JobStatus.SUCCESS.value), "success", "Success"),
                ("失败", str(JobStatus.FAILED.value), "danger", "Failed"),
            ],
        ),
        (
            "infra_backup_status",
            "数据库备份状态",
            "数据库备份执行状态",
            [
                ("备份中", str(BackupStatus.RUNNING.value), "primary", "Running"),
                ("成功", str(BackupStatus.SUCCESS.value), "success", "Success"),
                ("失败", str(BackupStatus.FAILED.value), "danger", "Failed"),
            ],
        ),
        (
            "infra_config_type",
            "参数值类型",
            "系统参数值校验类型",
            [
                ("字符串", ConfigValueType.STRING.value, "info", "String"),
                ("数字", ConfigValueType.NUMBER.value, "primary", "Number"),
                ("布尔", ConfigValueType.BOOLEAN.value, "success", "Boolean"),
                ("JSON", ConfigValueType.JSON.value, "warning", "JSON"),
            ],
        ),
    ]

    dict_types: list[DictType] = []
    dict_data_rows: list[DictData] = []
    for type_code, name, remark, items in dict_specs:
        dict_types.append(
            DictType(
                name=name,
                type=type_code,
                status=CommonStatus.NORMAL.value,
                is_builtin=True,
                remark=remark,
            )
        )
        for idx, (label, value, color_type, en_label) in enumerate(items, start=1):
            dict_data_rows.append(
                DictData(
                    dict_type=type_code,
                    label=label,
                    value=value,
                    sort=idx,
                    status=CommonStatus.NORMAL.value,
                    color_type=color_type,
                    label_i18n={"en-US": en_label},
                    is_default=(idx == 1),
                )
            )

    session.add_all(dict_types)
    await session.flush()
    session.add_all(dict_data_rows)
    await session.flush()
    return True


async def seed_initial_configs(session: AsyncSession) -> bool:
    """若系统参数表为空，则初始化站点配置、安全策略与基础设施默认参数。"""
    existing_id = await session.scalar(select(SysConfig.id).limit(1))
    if existing_id is not None:
        return False

    configs = [
        # 站点品牌配置（免鉴权公开字段）
        SysConfig(
            category="site",
            type="builtin",
            name="站点名称",
            config_key="site.name",
            value="Vue FastAPI Admin",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="站点简称",
            config_key="site.short_name",
            value="VFA",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="站点标语",
            config_key="site.slogan",
            value="企业级内部管理后台基座",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="站点描述",
            config_key="site.description",
            value="基于 Vue 3 + FastAPI 的内部管理系统",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="版权信息",
            config_key="site.copyright",
            value="Copyright © 2026 Vue FastAPI Admin",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="站点Logo",
            config_key="site.logo",
            value="",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="站点Favicon",
            config_key="site.favicon",
            value="",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="全站水印开关",
            config_key="site.watermark_enabled",
            value="false",
            value_type=ConfigValueType.BOOLEAN.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="系统维护模式",
            config_key="site.maintenance_mode",
            value="false",
            value_type=ConfigValueType.BOOLEAN.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="site",
            type="builtin",
            name="全站公告横幅",
            config_key="site.announcement_banner",
            value="",
            value_type=ConfigValueType.STRING.value,
            is_builtin=True,
            is_public=True,
        ),
        # 安全与密码策略
        SysConfig(
            category="security",
            type="builtin",
            name="密码最小长度",
            config_key="security.password_min_length",
            value="8",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="密码复杂度要求",
            config_key="security.password_require_complexity",
            value="true",
            value_type=ConfigValueType.BOOLEAN.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="密码有效期(天，0表示永不过期)",
            config_key="security.password_expire_days",
            value="0",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="历史密码不可复用次数",
            config_key="security.password_history_count",
            value="3",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="登录失败锁定阈值",
            config_key="security.login_max_fail_count",
            value="5",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="登录锁定时长(分钟)",
            config_key="security.login_lock_minutes",
            value="15",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="登录验证码开关",
            config_key="security.captcha_enabled",
            value="false",
            value_type=ConfigValueType.BOOLEAN.value,
            is_builtin=True,
            is_public=True,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="同账号单端登录开关",
            config_key="security.single_session",
            value="false",
            value_type=ConfigValueType.BOOLEAN.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="security",
            type="builtin",
            name="会话闲置超时时间(分钟)",
            config_key="security.session_idle_minutes",
            value="120",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        # 基础设施策略
        SysConfig(
            category="infra",
            type="builtin",
            name="单文件最大上传限制(MB)",
            config_key="infra.upload_max_size_mb",
            value="10",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="infra",
            type="builtin",
            name="允许上传文件扩展名白名单",
            config_key="infra.upload_allowed_extensions",
            value='["jpg","jpeg","png","gif","webp","svg","pdf","doc","docx","xls","xlsx","csv","txt","zip"]',
            value_type=ConfigValueType.JSON.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="infra",
            type="builtin",
            name="数据库备份保留天数",
            config_key="infra.backup_retention_days",
            value="30",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
        SysConfig(
            category="infra",
            type="builtin",
            name="系统日志保留天数",
            config_key="infra.log_retention_days",
            value="90",
            value_type=ConfigValueType.NUMBER.value,
            is_builtin=True,
            is_public=False,
        ),
    ]
    session.add_all(configs)
    await session.flush()
    return True


async def seed_initial_notify_templates(session: AsyncSession) -> bool:
    """若站内信模板表为空，则初始化内置消息模板。"""
    existing_id = await session.scalar(select(NotifyTemplate.id).limit(1))
    if existing_id is not None:
        return False

    templates = [
        NotifyTemplate(
            code="backup_failed",
            name="数据库备份失败通知",
            nickname="系统运维",
            content="数据库备份任务 {filename} 执行失败，错误信息：{error_msg}",
            type=NoticeType.NOTICE.value,
            params=["filename", "error_msg"],
            status=CommonStatus.NORMAL.value,
            is_builtin=True,
            remark="数据库自动/手动备份失败时发送给超级管理员",
        ),
        NotifyTemplate(
            code="notice_broadcast",
            name="系统公告推送",
            nickname="系统公告",
            content="【{title}】{summary}",
            type=NoticeType.ANNOUNCEMENT.value,
            params=["title", "summary"],
            status=CommonStatus.NORMAL.value,
            is_builtin=True,
            remark="发布系统公告时同步推送至目标用户站内信",
        ),
    ]
    session.add_all(templates)
    await session.flush()
    return True


async def seed_initial_jobs(session: AsyncSession) -> bool:
    """若定时任务表为空，则初始化 5 个内置定时任务。"""
    existing_id = await session.scalar(select(ScheduledJob.id).limit(1))
    if existing_id is not None:
        return False

    jobs = [
        ScheduledJob(
            name="数据库自动备份",
            handler_name="db_backup",
            handler_param={"include_uploads": False},
            cron_expression="0 2 * * *",
            status=JobStatus.NORMAL.value,
            retry_count=1,
            retry_interval=60,
            monitor_timeout=600,
            remark="每日凌晨2点自动备份 PostgreSQL 数据库",
        ),
        ScheduledJob(
            name="过期日志清理",
            handler_name="log_cleanup",
            handler_param={},
            cron_expression="0 3 * * *",
            status=JobStatus.NORMAL.value,
            retry_count=0,
            retry_interval=0,
            monitor_timeout=300,
            remark="按日志保留天数清理历史访问/登录/操作/异常日志",
        ),
        ScheduledJob(
            name="孤儿文件清理",
            handler_name="file_orphan_cleanup",
            handler_param={},
            cron_expression="0 4 * * 0",
            status=JobStatus.NORMAL.value,
            retry_count=0,
            retry_interval=0,
            monitor_timeout=300,
            remark="每周日凌晨4点清理无引用的孤儿上传文件",
        ),
        ScheduledJob(
            name="过期账号自动停用",
            handler_name="account_expire",
            handler_param={},
            cron_expression="*/30 * * * *",
            status=JobStatus.NORMAL.value,
            retry_count=0,
            retry_interval=0,
            monitor_timeout=120,
            remark="定期扫描超过 expire_at 的账号并自动停用",
        ),
        ScheduledJob(
            name="过期会话清理",
            handler_name="session_cleanup",
            handler_param={},
            cron_expression="0 * * * *",
            status=JobStatus.NORMAL.value,
            retry_count=0,
            retry_interval=0,
            monitor_timeout=120,
            remark="每小时清理已过期或已吊销的历史用户会话",
        ),
    ]
    session.add_all(jobs)
    await session.flush()
    return True


async def bootstrap_initial_data(
    session: AsyncSession,
    *,
    admin_password: Optional[str] = None,
) -> dict[str, bool]:
    """
    获取 PostgreSQL 事务级咨询锁 (pg_advisory_xact_lock)，
    依次幂等初始化 superuser / menus / apis / roles / dicts / configs / notify_templates / jobs。
    任何表已有数据时直接跳过对应步骤，并返回各模块是否执行了写入。
    """
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": BOOTSTRAP_ADVISORY_LOCK_KEY})

    superuser_seeded = await seed_initial_superuser(session, admin_password=admin_password)
    menus_seeded = await seed_initial_menus(session)
    apis_seeded = await seed_initial_apis(session)
    roles_seeded = await seed_initial_roles(session)
    dicts_seeded = await seed_initial_dicts(session)
    configs_seeded = await seed_initial_configs(session)
    templates_seeded = await seed_initial_notify_templates(session)
    jobs_seeded = await seed_initial_jobs(session)
    return {
        "superuser": superuser_seeded,
        "menus": menus_seeded,
        "apis": apis_seeded,
        "roles": roles_seeded,
        "dicts": dicts_seeded,
        "configs": configs_seeded,
        "notify_templates": templates_seeded,
        "jobs": jobs_seeded,
    }


async def run_bootstrap(*, admin_password: Optional[str] = None) -> dict[str, bool]:
    """在独立异步会话中执行幂等种子数据引导并提交事务。"""
    async with database.AsyncSessionLocal() as session:
        result = await bootstrap_initial_data(session, admin_password=admin_password)
        await session.commit()
        return result


async def _run_cli() -> None:
    """CLI 异步执行体：引导种子数据并释放连接池。"""
    try:
        result = await run_bootstrap()
    finally:
        await database.engine.dispose()

    module_labels = {
        "superuser": "超级管理员",
        "menus": "系统菜单与控件",
        "apis": "接口权限",
        "roles": "默认角色",
        "dicts": "内置数据字典",
        "configs": "系统参数配置",
        "notify_templates": "站内信模板",
        "jobs": "内置定时任务",
    }
    summary = "，".join(
        f"{label}: {'已初始化' if result[key] else '已存在，跳过'}" for key, label in module_labels.items()
    )
    logger.info(f"种子数据引导完成 -> {summary}")


def main() -> None:
    """种子数据引导命令行入口。"""
    asyncio.run(_run_cli())


if __name__ == "__main__":
    main()
