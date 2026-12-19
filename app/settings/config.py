import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用全局配置，优先从 .env 文件及环境变量加载。"""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    VERSION: str = "0.1.0"
    APP_TITLE: str = "Vue FastAPI Admin"
    PROJECT_NAME: str = "Vue FastAPI Admin"
    APP_DESCRIPTION: str = "Description"

    CORS_ORIGINS: list[str] = ["*"]
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: list[str] = ["*"]
    CORS_ALLOW_HEADERS: list[str] = ["*"]

    DEBUG: bool = True
    ENABLE_DOCS: bool = True
    ENABLE_SCHEDULER: bool = True
    INITIAL_ADMIN_PASSWORD: str = ""
    STORAGE_DIR: str = "data/uploads"
    BACKUP_DIR: str = "data/backups"

    PROJECT_ROOT: str = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
    BASE_DIR: str = os.path.abspath(os.path.join(PROJECT_ROOT, os.pardir))
    LOGS_ROOT: str = os.path.join(BASE_DIR, "app/logs")
    SECRET_KEY: str = "3488a63e1765035d386f05409663f55c83bfae3b3c61a932744b20ad14244dcf"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7

    # PostgreSQL + asyncpg 数据库连接与连接池配置
    DATABASE_URL: str = "postgresql+asyncpg://root:admin123@localhost:5432/vue_fastapi_admin"
    TEST_DATABASE_URL: str = "postgresql+asyncpg://root:admin123@localhost:5432/vue_fastapi_admin_test"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_ECHO: bool = False
    DB_STATEMENT_CACHE_SIZE: int = 100
    DB_USE_NULL_POOL: bool = False

    DATETIME_FORMAT: str = "%Y-%m-%d %H:%M:%S"

    # AI Agent 助手配置
    AI_ENCRYPTION_KEY: str = ""
    AI_PROXY_URL: str = ""
    AI_MAX_CONCURRENCY: int = 8
    AI_APPROVAL_EXPIRE_MINUTES: int = 15
    AI_TEMP_DIR: str = "data/agent_temp"


settings = Settings()
