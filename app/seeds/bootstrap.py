import asyncio

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.api import api_controller
from app.controllers.user import user_controller
from app.core import database
from app.log import logger
from app.models.admin import Api, Menu, Role, User
from app.schemas.menus import MenuType
from app.schemas.users import UserCreate
from app.seeds.menu_seed import seed_initial_menus

BOOTSTRAP_ADVISORY_LOCK_KEY: int = 88420193


async def seed_initial_superuser(session: AsyncSession) -> bool:
    """若系统尚无用户，则初始化默认超级管理员账号。"""
    existing_user_id = await session.scalar(select(User.id).limit(1))
    if existing_user_id is not None:
        return False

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
    return True


async def seed_initial_apis(session: AsyncSession) -> bool:
    """若系统尚无 API 记录，则扫描路由初始化接口权限表。"""
    existing_api_id = await session.scalar(select(Api.id).limit(1))
    if existing_api_id is not None:
        return False

    await api_controller.refresh_api(session)
    return True


async def seed_initial_roles(session: AsyncSession) -> bool:
    """若系统尚无角色，则初始化管理员与普通用户默认角色权限。"""
    existing_role_id = await session.scalar(select(Role.id).limit(1))
    if existing_role_id is not None:
        return False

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
    return True


async def bootstrap_initial_data(session: AsyncSession) -> dict[str, bool]:
    """
    获取 PostgreSQL 事务级咨询锁 (pg_advisory_xact_lock)，
    依次幂等初始化 superuser / menus / apis / roles。
    任何表已有数据时直接跳过对应步骤，并返回各模块是否执行了写入。
    """
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": BOOTSTRAP_ADVISORY_LOCK_KEY})

    superuser_seeded = await seed_initial_superuser(session)
    menus_seeded = await seed_initial_menus(session)
    apis_seeded = await seed_initial_apis(session)
    roles_seeded = await seed_initial_roles(session)
    return {
        "superuser": superuser_seeded,
        "menus": menus_seeded,
        "apis": apis_seeded,
        "roles": roles_seeded,
    }


async def run_bootstrap() -> dict[str, bool]:
    """在独立异步会话中执行幂等种子数据引导并提交事务。"""
    async with database.AsyncSessionLocal() as session:
        result = await bootstrap_initial_data(session)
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
