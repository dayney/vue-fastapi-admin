import asyncio
import sys
from pathlib import Path

ROOT_DIR = str(Path(__file__).resolve().parents[1])
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.core import database  # noqa: E402
from app.models.base import Base  # noqa: E402
from app.settings.config import settings  # noqa: E402

TEST_ADMIN_PASSWORD = "TestAdmin!2026"


def ensure_test_database_configured() -> None:
    """强制将模块级数据库引擎切换至测试库（NullPool），防止误操作开发库或跨事件循环复用连接。"""
    database.configure_database(settings.TEST_DATABASE_URL, use_null_pool=True)
    if database.engine.url.database != "vue_fastapi_admin_test":
        raise RuntimeError(f"拒绝在非测试库上执行测试初始化: {database.engine.url!r}")


def reset_test_database() -> None:
    """清空并按最新 ORM 元数据重建测试库表结构（含部分唯一索引）。"""
    ensure_test_database_configured()

    async def _recreate_schema() -> None:
        async with database.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await database.engine.dispose()

    asyncio.run(_recreate_schema())
    ensure_test_database_configured()


def seed_test_database(*, admin_password: str | None = TEST_ADMIN_PASSWORD) -> dict[str, bool]:
    """显式在测试库上执行幂等种子数据初始化并释放临时连接。"""
    ensure_test_database_configured()
    from app.seeds.bootstrap import run_bootstrap

    async def _seed() -> dict[str, bool]:
        try:
            return await run_bootstrap(admin_password=admin_password)
        finally:
            await database.engine.dispose()

    result = asyncio.run(_seed())
    ensure_test_database_configured()
    return result


# 导入测试模块即刻锁定测试库配置，避免 app 导入阶段持有默认开发库连接池
ensure_test_database_configured()
