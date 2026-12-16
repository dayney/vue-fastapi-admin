import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.models  # noqa: F401
from alembic import context
from app.models.base import Base
from app.settings.config import settings

# Alembic 配置对象，用于读取 alembic.ini 中的基础配置
config = context.config

# 从应用配置动态注入数据库连接串（对 % 做转义以兼容 ConfigParser）
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("%", "%%"))

# 初始化日志配置
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 绑定全量 SQLAlchemy 模型元数据以支持 autogenerate
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """以离线模式运行迁移（仅输出 SQL，不连接数据库）。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """在同步连接上下文中执行迁移脚本。"""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """以异步在线模式创建引擎并执行迁移。"""
    connect_args = {"statement_cache_size": 0} if settings.DB_STATEMENT_CACHE_SIZE == 0 else {}
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """以在线模式运行迁移。"""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
