#!/usr/bin/env bash
set -euo pipefail

# ==========================================
# Vue FastAPI Admin 一键容器化部署脚本
# ==========================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${PROJECT_ROOT}/.env.docker"
NO_CACHE=false
BUILD_ONLY=false

usage() {
    cat <<EOF
用法: $0 [选项]

选项:
  --env-file <路径>   指定环境变量文件（默认: .env.docker）
  --no-cache          构建镜像时禁用缓存
  --build-only        仅构建镜像，不启动容器
  -h, --help          显示帮助信息
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --env-file)
            if [[ $# -lt 2 ]]; then
                echo "错误: --env-file 缺少文件路径参数。" >&2
                exit 1
            fi
            ENV_FILE="$2"
            shift 2
            ;;
        --no-cache)
            NO_CACHE=true
            shift
            ;;
        --build-only)
            BUILD_ONLY=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "错误: 未知参数 '$1'。" >&2
            usage >&2
            exit 1
            ;;
    esac
done

# 解析 env 文件中的指定键值（避免 source 执行任意 shell 代码）
read_env_value() {
    local file="$1"
    local target_key="$2"
    local line key val
    while IFS= read -r line || [[ -n "$line" ]]; do
        # 去除行尾 \r 与注释/空行
        line="${line%$'\r'}"
        [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
        if [[ "$line" != *=* ]]; then
            continue
        fi
        key="${line%%=*}"
        val="${line#*=}"
        key="$(printf '%s' "$key" | xargs)"
        if [[ "$key" == "$target_key" ]]; then
            # 去除首尾成对引号
            if [[ "$val" =~ ^\".*\"$ ]] || [[ "$val" =~ ^\'.*\'$ ]]; then
                val="${val:1:${#val}-2}"
            fi
            printf '%s' "$val"
            return 0
        fi
    done < "$file"
    return 1
}

# 1. 校验 Docker 与 Compose 环境
if ! command -v docker >/dev/null 2>&1; then
    echo "错误: 未检测到 docker 命令，请先安装 Docker。" >&2
    exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
    echo "错误: 未检测到 docker compose v2 插件。" >&2
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "错误: Docker 守护进程未运行，请先启动 Docker Desktop 或 dockerd 服务。" >&2
    exit 1
fi

# 2. 校验环境变量文件与关键密钥（Fail-Fast）
if [[ ! -f "$ENV_FILE" ]]; then
    echo "错误: 未找到环境配置文件: ${ENV_FILE}" >&2
    echo "请先复制模板: cp .env.docker.example .env.docker 并修改其中的密钥与密码。" >&2
    exit 1
fi

PG_PASSWORD="$(read_env_value "$ENV_FILE" "POSTGRES_PASSWORD" || true)"
APP_SECRET_KEY="$(read_env_value "$ENV_FILE" "SECRET_KEY" || true)"
APP_DEBUG="$(read_env_value "$ENV_FILE" "DEBUG" || true)"
WEB_PORT="$(read_env_value "$ENV_FILE" "WEB_PORT" || true)"
WEB_PORT="${WEB_PORT:-8080}"

if [[ -z "$PG_PASSWORD" || "$PG_PASSWORD" == "change-me-strong-pg-password" ]]; then
    echo "错误: POSTGRES_PASSWORD 未设置或仍为示例占位符，拒绝部署。" >&2
    exit 1
fi

DEBUG_LOWER="$(printf '%s' "${APP_DEBUG:-false}" | tr '[:upper:]' '[:lower:]')"
if [[ "$DEBUG_LOWER" != "true" && "$DEBUG_LOWER" != "1" && "$DEBUG_LOWER" != "yes" ]]; then
    DEFAULT_SOURCE_KEY="3488a63e1765035d386f05409663f55c83bfae3b3c61a932744b20ad14244dcf"
    if [[ -z "$APP_SECRET_KEY" \
        || "$APP_SECRET_KEY" == "$DEFAULT_SOURCE_KEY" \
        || "$APP_SECRET_KEY" == "change-me-to-a-secure-random-hex-key" \
        || "$APP_SECRET_KEY" == "change-me-to-a-64-char-random-hex-secret-key" ]]; then
        echo "错误: 生产模式下 SECRET_KEY 未设置或仍为默认/占位符值，拒绝部署。" >&2
        exit 1
    fi
    if [[ ${#APP_SECRET_KEY} -lt 32 ]]; then
        echo "错误: SECRET_KEY 长度必须至少为 32 位（当前: ${#APP_SECRET_KEY}），拒绝部署。" >&2
        exit 1
    fi
fi

# 3. 校验 compose 配置并构建镜像
cd "$PROJECT_ROOT"
docker compose --env-file "$ENV_FILE" config -q

BUILD_ARGS=()
if [[ "$NO_CACHE" == "true" ]]; then
    BUILD_ARGS+=(--no-cache)
fi

echo "==> 开始构建后端与前端镜像..."
docker compose --env-file "$ENV_FILE" build "${BUILD_ARGS[@]}"

if [[ "$BUILD_ONLY" == "true" ]]; then
    echo "==> 镜像构建完成（已指定 --build-only，跳过启动容器）。"
    exit 0
fi

# 4. 启动 3 容器编排并等待健康检查全部通过
echo "==> 启动 PostgreSQL、FastAPI 后端与 Nginx 前端服务并等待健康就绪..."
docker compose --env-file "$ENV_FILE" up -d --wait --remove-orphans

echo ""
echo "==> 部署完成！当前服务状态："
docker compose --env-file "$ENV_FILE" ps
echo ""
echo "访问入口: http://127.0.0.1:${WEB_PORT}"
echo "健康探针: http://127.0.0.1:${WEB_PORT}/health"
echo "就绪探针: http://127.0.0.1:${WEB_PORT}/ready"
echo "运维验收: ./deploy/smoke-test.sh --env-file ${ENV_FILE}"
