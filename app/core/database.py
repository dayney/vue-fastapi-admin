from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.settings.config import settings


def _build_connect_args() -> dict[str, Any]:
    """构建 asyncpg 连接参数（如事务连接池模式关闭 statement_cache_size）。"""
    connect_args: dict[str, Any] = {}
    if settings.DB_STATEMENT_CACHE_SIZE == 0:
        connect_args["statement_cache_size"] = 0
    elif settings.DB_STATEMENT_CACHE_SIZE > 0:
        connect_args["statement_cache_size"] = settings.DB_STATEMENT_CACHE_SIZE
    return connect_args


def create_engine_from_url(url: str, *, use_null_pool: bool = False) -> AsyncEngine:
    """根据数据库连接串创建 SQLAlchemy 异步引擎。"""
    kwargs: dict[str, Any] = {
        "echo": settings.DB_ECHO,
        "connect_args": _build_connect_args(),
    }
    if use_null_pool:
        # NullPool 不支持 pool_size / max_overflow 参数，适合测试环境避免跨事件循环复用连接冲突
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = settings.DB_POOL_SIZE
        kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW

    return create_async_engine(url, **kwargs)


engine: AsyncEngine = create_engine_from_url(
    settings.DATABASE_URL,
    use_null_pool=settings.DB_USE_NULL_POOL,
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def configure_database(url: str, *, use_null_pool: bool = True) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """重新绑定模块级 engine 与 AsyncSessionLocal，供测试切换至测试库与 NullPool。"""
    global engine, AsyncSessionLocal
    new_engine = create_engine_from_url(url, use_null_pool=use_null_pool)
    # 同步刷新旧引用上的 bind，防止提前导入 AsyncSessionLocal 的模块仍指向旧引擎
    AsyncSessionLocal.configure(bind=new_engine)
    engine = new_engine
    AsyncSessionLocal = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, AsyncSessionLocal


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖注入使用的异步数据库会话生成器。"""
    async with AsyncSessionLocal() as session:
        yield session
