import asyncio
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update

from app import app
from app.core import database
from app.models.admin import Api, Menu, Role, User
from app.models.config import SysConfig
from app.models.dict import DictData, DictType
from app.models.job import ScheduledJob
from app.models.notice import NotifyTemplate
from app.seeds.bootstrap import run_bootstrap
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
