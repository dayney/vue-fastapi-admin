#!/bin/sh
set -eu

# ==========================================
# 后端容器启动入口（Fail-Fast 校验 + 迁移 + 幂等种子 + 单 Worker 生产启动）
# ==========================================

# 1. 数据库连接串必填校验
if [ -z "${DATABASE_URL:-}" ]; then
    echo "错误: 未配置 DATABASE_URL 环境变量，拒绝启动。" >&2
    exit 1
fi

# 2. 生产模式下密钥强校验（防止默认/占位符 SECRET_KEY 带病上线）
DEBUG_LOWER="$(printf '%s' "${DEBUG:-false}" | tr '[:upper:]' '[:lower:]')"
case "$DEBUG_LOWER" in
    true|1|yes)
        echo "提示: 当前处于 DEBUG=${DEBUG} 调试模式，跳过 SECRET_KEY 生产强度校验。"
        ;;
    *)
        DEFAULT_SOURCE_KEY="3488a63e1765035d386f05409663f55c83bfae3b3c61a932744b20ad14244dcf"
        PLACEHOLDER_KEY_1="change-me-to-a-secure-random-hex-key"
        PLACEHOLDER_KEY_2="change-me-to-a-64-char-random-hex-secret-key"
        CURRENT_KEY="${SECRET_KEY:-}"

        if [ -z "$CURRENT_KEY" ]; then
            echo "错误: 生产模式(DEBUG=false)下必须显式配置 SECRET_KEY，拒绝启动。" >&2
            exit 1
        fi
        if [ "$CURRENT_KEY" = "$DEFAULT_SOURCE_KEY" ] || [ "$CURRENT_KEY" = "$PLACEHOLDER_KEY_1" ] || [ "$CURRENT_KEY" = "$PLACEHOLDER_KEY_2" ]; then
            echo "错误: 检测到默认或示例占位符 SECRET_KEY，存在严重安全风险，拒绝启动。" >&2
            exit 1
        fi
        if [ "${#CURRENT_KEY}" -lt 32 ]; then
            echo "错误: SECRET_KEY 长度必须至少为 32 个字符（当前: ${#CURRENT_KEY}），拒绝启动。" >&2
            exit 1
        fi
        ;;
esac

# 3. 确保持久化上传与备份目录存在
STORAGE_PATH="${STORAGE_DIR:-data/uploads}"
BACKUP_PATH="${BACKUP_DIR:-data/backups}"
mkdir -p "$STORAGE_PATH" "$BACKUP_PATH"

# 4. 按开关执行数据库迁移（默认开启）
RUN_MIGRATIONS_LOWER="$(printf '%s' "${RUN_MIGRATIONS:-true}" | tr '[:upper:]' '[:lower:]')"
if [ "$RUN_MIGRATIONS_LOWER" = "true" ] || [ "$RUN_MIGRATIONS_LOWER" = "1" ]; then
    echo "正在执行 Alembic 数据库迁移..."
    alembic upgrade head
else
    echo "已跳过数据库迁移（RUN_MIGRATIONS=${RUN_MIGRATIONS:-false}）。"
fi

# 5. 按开关执行幂等种子初始化（默认开启）
RUN_SEED_LOWER="$(printf '%s' "${RUN_SEED:-true}" | tr '[:upper:]' '[:lower:]')"
SEED_SYNC_LOWER="$(printf '%s' "${SEED_SYNC_SYSTEM:-false}" | tr '[:upper:]' '[:lower:]')"
if [ "$RUN_SEED_LOWER" = "true" ] || [ "$RUN_SEED_LOWER" = "1" ]; then
    if [ "$SEED_SYNC_LOWER" = "true" ] || [ "$SEED_SYNC_LOWER" = "1" ]; then
        echo "正在执行种子数据引导与系统元数据增量同步..."
        python -m app.seeds.bootstrap --sync-system
    else
        echo "正在执行幂等种子数据引导..."
        python -m app.seeds.bootstrap
    fi
else
    echo "已跳过种子数据引导（RUN_SEED=${RUN_SEED:-false}）。"
fi

# 6. 以 exec 接管 PID 1 启动 Uvicorn（确保 SIGTERM 优雅停机触发 FastAPI lifespan）
# 注意：因 app/core/cache.py (LocalCache) 与 app/core/rate_limit.py (InMemoryRateLimiter)
# 当前均为进程内内存状态，必须显式锁定 --workers 1，避免多进程缓存不一致与限流阈值倍增。
echo "正在启动 FastAPI 服务（--workers 1，监听 ${APP_HOST:-0.0.0.0}:${APP_PORT:-9999}）..."
exec uvicorn app:app \
    --host "${APP_HOST:-0.0.0.0}" \
    --port "${APP_PORT:-9999}" \
    --workers 1 \
    --proxy-headers \
    --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}" \
    --log-level "${LOG_LEVEL:-info}"
