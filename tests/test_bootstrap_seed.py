import asyncio
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import selectinload

from app import app
from app.core import database
from app.models.admin import Api, Menu, Role, User
from app.models.config import SysConfig
from app.models.dict import DictData, DictType
from app.models.enums import CommonStatus, MenuType
from app.models.job import ScheduledJob
from app.models.notice import NotifyTemplate
from app.seeds.bootstrap import _BUILTIN_CONFIG_SPECS, run_bootstrap, run_sync_system
from app.seeds.menu_seed import DEFAULT_PAGE_CONTROLS, SYSTEM_PAGES
from app.utils.password import verify_password
from tests.conftest import (
    TEST_ADMIN_PASSWORD,
    ensure_test_database_configured,
    reset_test_database,
    seed_test_database,
)

EXPECTED_SEEDED_MENUS = 1 + len(SYSTEM_PAGES) + 1 + len(DEFAULT_PAGE_CONTROLS)


class TestBootstrapSeedDecoupling(unittest.TestCase):
    """验证种子数据与 lifespan 解耦、零复活语义、随机强密码及 PG 咨询锁并发安全。"""

    @staticmethod
    def _fetch_table_counts() -> dict[str, int]:
        async def _query() -> dict[str, int]:
            try:
                async with database.AsyncSessionLocal() as session:
                    return {
                        "user": int(await session.scalar(select(func.count(User.id))) or 0),
                        "menu": int(await session.scalar(select(func.count(Menu.id))) or 0),
                        "api": int(await session.scalar(select(func.count(Api.id))) or 0),
                        "role": int(await session.scalar(select(func.count(Role.id))) or 0),
                        "dict_type": int(await session.scalar(select(func.count(DictType.id))) or 0),
                        "dict_data": int(await session.scalar(select(func.count(DictData.id))) or 0),
                        "sys_config": int(await session.scalar(select(func.count(SysConfig.id))) or 0),
                        "notify_template": int(await session.scalar(select(func.count(NotifyTemplate.id))) or 0),
                        "scheduled_job": int(await session.scalar(select(func.count(ScheduledJob.id))) or 0),
                    }
            finally:
                await database.engine.dispose()

        counts = asyncio.run(_query())
        ensure_test_database_configured()
        return counts

    def test_01_lifespan_does_not_seed_empty_database(self):
        reset_test_database()
        with TestClient(app):
            pass

        counts = self._fetch_table_counts()
        self.assertEqual(
            counts,
            {
                "user": 0,
                "menu": 0,
                "api": 0,
                "role": 0,
                "dict_type": 0,
                "dict_data": 0,
                "sys_config": 0,
                "notify_template": 0,
                "scheduled_job": 0,
            },
        )

    def test_02_bootstrap_initializes_empty_database_and_skips_when_populated(self):
        reset_test_database()

        first_result = seed_test_database()
        self.assertEqual(
            first_result,
            {
                "superuser": True,
                "menus": True,
                "apis": True,
                "roles": True,
                "dicts": True,
                "configs": True,
                "notify_templates": True,
                "jobs": True,
            },
        )
        first_counts = self._fetch_table_counts()
        self.assertEqual(first_counts["user"], 1)
        self.assertEqual(first_counts["menu"], EXPECTED_SEEDED_MENUS)
        self.assertEqual(first_counts["role"], 2)
        self.assertEqual(first_counts["dict_type"], 11)
        self.assertGreater(first_counts["dict_data"], 30)
        self.assertGreater(first_counts["sys_config"], 15)
        self.assertEqual(first_counts["notify_template"], 2)
        self.assertEqual(first_counts["scheduled_job"], 5)
        self.assertGreater(first_counts["api"], 0)

        second_result = seed_test_database()
        self.assertEqual(
            second_result,
            {
                "superuser": False,
                "menus": False,
                "apis": False,
                "roles": False,
                "dicts": False,
                "configs": False,
                "notify_templates": False,
                "jobs": False,
            },
        )
        second_counts = self._fetch_table_counts()
        self.assertEqual(second_counts, first_counts)

    def test_03_deleted_menus_and_controls_never_resurrect(self):
        reset_test_database()
        seed_test_database()

        async def _mutate_menus() -> None:
            try:
                async with database.AsyncSessionLocal() as session:
                    await session.execute(delete(Menu).where(Menu.path == "/top-menu"))
                    await session.execute(delete(Menu).where(Menu.perms == "system:role:tab:api"))
                    await session.execute(update(Menu).where(Menu.path == "role").values(name="角色管理-自定义"))
                    await session.commit()
            finally:
                await database.engine.dispose()

        asyncio.run(_mutate_menus())
        ensure_test_database_configured()

        rerun_result = seed_test_database()
        self.assertFalse(any(rerun_result.values()))

        with TestClient(app):
            pass

        async def _inspect_menus() -> tuple[Menu | None, Menu | None, str | None, int]:
            try:
                async with database.AsyncSessionLocal() as session:
                    top_menu = await session.scalar(select(Menu).where(Menu.path == "/top-menu"))
                    role_api_tab = await session.scalar(select(Menu).where(Menu.perms == "system:role:tab:api"))
                    role_name = await session.scalar(select(Menu.name).where(Menu.path == "role"))
                    total_count = int(await session.scalar(select(func.count(Menu.id))) or 0)
                    return top_menu, role_api_tab, role_name, total_count
            finally:
                await database.engine.dispose()

        top_menu, role_api_tab, role_name, total_count = asyncio.run(_inspect_menus())
        ensure_test_database_configured()

        self.assertIsNone(top_menu)
        self.assertIsNone(role_api_tab)
        self.assertEqual(role_name, "角色管理-自定义")
        self.assertEqual(total_count, EXPECTED_SEEDED_MENUS - 2)

    def test_04_concurrent_bootstrap_is_safe_under_advisory_lock(self):
        reset_test_database()

        async def _concurrent_bootstrap() -> list[dict[str, bool]]:
            try:
                return list(
                    await asyncio.gather(*(run_bootstrap(admin_password=TEST_ADMIN_PASSWORD) for _ in range(4)))
                )
            finally:
                await database.engine.dispose()

        results = asyncio.run(_concurrent_bootstrap())
        ensure_test_database_configured()

        self.assertEqual(len(results), 4)
        self.assertEqual(sum(1 for item in results if all(item.values())), 1)
        self.assertEqual(sum(1 for item in results if not any(item.values())), 3)

        counts = self._fetch_table_counts()
        self.assertEqual(counts["user"], 1)
        self.assertEqual(counts["menu"], EXPECTED_SEEDED_MENUS)
        self.assertEqual(counts["role"], 2)
        self.assertEqual(counts["dict_type"], 11)
        self.assertEqual(counts["scheduled_job"], 5)
        self.assertGreater(counts["api"], 0)

    def test_05_bootstrap_generates_random_password_when_not_configured(self):
        reset_test_database()
        result = seed_test_database(admin_password="")
        self.assertTrue(result["superuser"])

        async def _get_admin_hash() -> str:
            try:
                async with database.AsyncSessionLocal() as session:
                    pwd = await session.scalar(select(User.password).where(User.username == "admin"))
                    assert pwd is not None
                    return pwd
            finally:
                await database.engine.dispose()

        pwd_hash = asyncio.run(_get_admin_hash())
        ensure_test_database_configured()
        self.assertFalse(verify_password("123456", pwd_hash))

    def test_06_sync_system_upgrades_legacy_menu_and_api_tables(self):
        reset_test_database()

        async def _seed_legacy_db() -> tuple[int, str]:
            try:
                async with database.AsyncSessionLocal() as session:
                    legacy_user = User(
                        username="legacy_admin",
                        nickname="老库管理员",
                        email="legacy_admin@example.com",
                        password="legacy-hashed-password-unchanged",
                        status=CommonStatus.NORMAL.value,
                        is_superuser=True,
                    )
                    session.add(legacy_user)

                    # 模拟老库仅有 /system 目录 + 旧 6 菜单，且无内置标记、无 component_name、无按钮控件
                    catalog = Menu(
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
                        always_show=False,
                        is_builtin=False,
                    )
                    session.add(catalog)
                    await session.flush()

                    legacy_specs = [
                        ("用户管理-老系统", "user", 10, "/system/user"),
                        ("部门管理", "dept", 20, "/system/dept"),
                        ("角色管理", "role", 30, "/system/role"),
                        ("菜单管理", "menu", 40, "/system/menu"),
                        ("API管理", "api", 50, "/system/api"),
                        ("审计日志", "auditlog", 60, "/system/auditlog"),
                    ]
                    legacy_pages: list[Menu] = []
                    for name, path, sort, component in legacy_specs:
                        legacy_pages.append(
                            Menu(
                                menu_type=MenuType.MENU.value,
                                name=name,
                                path=path,
                                sort=sort,
                                parent_id=catalog.id,
                                status=CommonStatus.NORMAL.value,
                                is_hidden=False,
                                component=component,
                                component_name="",
                                keepalive=False,
                                is_builtin=False,
                            )
                        )
                    session.add_all(legacy_pages)
                    await session.flush()

                    admin_role = Role(
                        name="管理员",
                        code="admin",
                        desc="老库管理员角色",
                        status=CommonStatus.NORMAL.value,
                        is_builtin=True,
                        menus=[catalog, *legacy_pages],
                        apis=[],
                    )
                    session.add(admin_role)
                    await session.commit()
                    return int(legacy_user.id), legacy_user.password or ""
            finally:
                await database.engine.dispose()

        legacy_uid, legacy_pwd = asyncio.run(_seed_legacy_db())
        ensure_test_database_configured()

        async def _run_sync() -> dict[str, int]:
            try:
                return await run_sync_system()
            finally:
                await database.engine.dispose()

        first_sync = asyncio.run(_run_sync())
        ensure_test_database_configured()

        self.assertEqual(first_sync["pages_added"], len(SYSTEM_PAGES) - 6)
        self.assertEqual(first_sync["controls_added"], len(DEFAULT_PAGE_CONTROLS))
        self.assertEqual(first_sync["dict_types_added"], 11)
        self.assertEqual(first_sync["configs_added"], len(_BUILTIN_CONFIG_SPECS))
        self.assertEqual(first_sync["notify_templates_added"], 2)
        self.assertEqual(first_sync["jobs_added"], 5)
        self.assertGreater(first_sync["apis_total"], 0)
        self.assertGreater(first_sync["admin_menus_added"], 0)
        self.assertEqual(first_sync["admin_apis_added"], first_sync["apis_total"])

        async def _inspect_upgraded_db() -> None:
            try:
                async with database.AsyncSessionLocal() as session:
                    catalog = await session.scalar(
                        select(Menu).where(Menu.path == "/system", Menu.menu_type == MenuType.CATALOG.value)
                    )
                    assert catalog is not None
                    self.assertTrue(catalog.is_builtin)
                    self.assertTrue(catalog.always_show)
                    self.assertEqual(catalog.status, CommonStatus.NORMAL.value)

                    pages = list(
                        (
                            await session.scalars(
                                select(Menu).where(
                                    Menu.parent_id == catalog.id,
                                    Menu.menu_type == MenuType.MENU.value,
                                )
                            )
                        ).all()
                    )
                    self.assertEqual(len(pages), len(SYSTEM_PAGES))
                    by_path = {p.path: p for p in pages}
                    self.assertEqual(by_path["user"].name, "用户管理-老系统")
                    self.assertEqual(by_path["user"].component_name, "SystemUser")
                    self.assertEqual(by_path["user"].sort, 1)
                    self.assertTrue(by_path["user"].is_builtin)

                    controls = list(
                        (
                            await session.scalars(
                                select(Menu).where(
                                    Menu.menu_type.in_([MenuType.BUTTON.value, MenuType.TAB.value]),
                                )
                            )
                        ).all()
                    )
                    self.assertEqual(len(controls), len(DEFAULT_PAGE_CONTROLS))
                    self.assertIn("system:user:sensitive", {c.perms for c in controls})

                    public_post_all = await session.scalar(
                        select(Api).where(Api.method == "GET", Api.path == "/api/v1/post/all")
                    )
                    public_dash = await session.scalar(
                        select(Api).where(Api.method == "GET", Api.path == "/api/v1/monitor/dashboard")
                    )
                    assert public_post_all is not None and public_dash is not None
                    self.assertTrue(public_post_all.is_public)
                    self.assertTrue(public_dash.is_public)

                    admin_role = await session.scalar(
                        select(Role)
                        .options(selectinload(Role.menus), selectinload(Role.apis))
                        .where(Role.code == "admin")
                    )
                    assert admin_role is not None
                    self.assertEqual(len(admin_role.menus), 1 + len(SYSTEM_PAGES) + len(DEFAULT_PAGE_CONTROLS))
                    self.assertEqual(len(admin_role.apis), first_sync["apis_total"])

                    # 老用户保持原封不动
                    user_count = int(await session.scalar(select(func.count(User.id))) or 0)
                    self.assertEqual(user_count, 1)
                    kept_user = await session.scalar(select(User).where(User.id == legacy_uid))
                    assert kept_user is not None
                    self.assertEqual(kept_user.username, "legacy_admin")
                    self.assertEqual(kept_user.password, legacy_pwd)
                    self.assertEqual(kept_user.email, "legacy_admin@example.com")
            finally:
                await database.engine.dispose()

        asyncio.run(_inspect_upgraded_db())
        ensure_test_database_configured()

        counts_after_first = self._fetch_table_counts()
        self.assertEqual(counts_after_first["dict_type"], 11)
        self.assertEqual(counts_after_first["sys_config"], len(_BUILTIN_CONFIG_SPECS))
        self.assertEqual(counts_after_first["notify_template"], 2)
        self.assertEqual(counts_after_first["scheduled_job"], 5)

        # 重复执行幂等：所有新增字段均应为 0
        second_sync = asyncio.run(_run_sync())
        ensure_test_database_configured()
        for key in (
            "pages_added",
            "controls_added",
            "dict_types_added",
            "dict_data_added",
            "configs_added",
            "notify_templates_added",
            "jobs_added",
            "admin_menus_added",
            "admin_apis_added",
        ):
            self.assertEqual(second_sync[key], 0, f"expected {key} == 0 on rerun, got {second_sync}")
        self.assertEqual(self._fetch_table_counts(), counts_after_first)


if __name__ == "__main__":
    unittest.main(verbosity=2)
