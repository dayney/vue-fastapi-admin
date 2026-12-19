# syntax=docker/dockerfile:1.7

# ==========================================
# 阶段 1：使用 uv 依据 uv.lock 构建纯净虚拟环境
# ==========================================
FROM python:3.11-slim-bookworm AS builder

WORKDIR /opt/vue-fastapi-admin

COPY --from=ghcr.io/astral-sh/uv:0.7 /uv /uvx /usr/local/bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project


# ==========================================
# 阶段 2：最小化生产运行时镜像（非 root + PG 16 客户端）
# ==========================================
FROM python:3.11-slim-bookworm AS runtime

WORKDIR /opt/vue-fastapi-admin

ENV TZ=Asia/Shanghai \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/vue-fastapi-admin/.venv/bin:$PATH"

# 安装运行时最小依赖与 PostgreSQL 16 官方客户端（保证 pg_dump 主版本与 postgres:16-alpine 一致）
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl gnupg tzdata \
    && ln -snf "/usr/share/zoneinfo/$TZ" /etc/localtime \
    && echo "$TZ" > /etc/timezone \
    && install -d -m 0755 /usr/share/keyrings \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
        | gpg --dearmor -o /usr/share/keyrings/postgresql-archive-keyring.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/postgresql-archive-keyring.gpg] http://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && apt-get purge -y --auto-remove gnupg \
    && rm -rf /var/lib/apt/lists/*

# 创建非 root 运行用户
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid 1000 --no-create-home --shell /usr/sbin/nologin appuser

# 复制已构建依赖与业务源码（严禁打包 .env / .git / data / tests）
COPY --from=builder /opt/vue-fastapi-admin/.venv /opt/vue-fastapi-admin/.venv
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./alembic.ini
COPY deploy/entrypoint.sh ./deploy/entrypoint.sh

# 预先创建持久化与日志目录并移交所有权，确保非 root 用户与新建命名卷可写
RUN mkdir -p /opt/vue-fastapi-admin/data/uploads \
             /opt/vue-fastapi-admin/data/backups \
             /opt/vue-fastapi-admin/app/logs \
    && chmod +x /opt/vue-fastapi-admin/deploy/entrypoint.sh \
    && chown -R appuser:appuser /opt/vue-fastapi-admin

USER appuser

EXPOSE 9999

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:9999/health || exit 1

ENTRYPOINT ["/opt/vue-fastapi-admin/deploy/entrypoint.sh"]
