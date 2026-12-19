#!/usr/bin/env bash
set -euo pipefail

# ==========================================
# Vue FastAPI Admin 容器部署全链路自动化冒烟验收脚本
# ==========================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${PROJECT_ROOT}/.env.docker"

usage() {
    cat <<EOF
用法: $0 [选项]

选项:
  --env-file <路径>   指定环境变量文件（默认: .env.docker）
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

read_env_value() {
    local file="$1"
    local target_key="$2"
    local line key val
    while IFS= read -r line || [[ -n "$line" ]]; do
        line="${line%$'\r'}"
        [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
        [[ "$line" != *=* ]] && continue
        key="${line%%=*}"
        val="${line#*=}"
        key="$(printf '%s' "$key" | xargs)"
        if [[ "$key" == "$target_key" ]]; then
            if [[ "$val" =~ ^\".*\"$ ]] || [[ "$val" =~ ^\'.*\'$ ]]; then
                val="${val:1:${#val}-2}"
            fi
            printf '%s' "$val"
            return 0
        fi
    done < "$file"
    return 1
}

if [[ ! -f "$ENV_FILE" ]]; then
    echo "错误: 未找到环境配置文件: ${ENV_FILE}" >&2
    exit 1
fi

for cmd in docker curl python3; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "错误: 缺少必要命令行工具: ${cmd}" >&2
        exit 1
    fi
done

WEB_PORT="$(read_env_value "$ENV_FILE" "WEB_PORT" || true)"
WEB_PORT="${WEB_PORT:-8080}"
ADMIN_PASSWORD="$(read_env_value "$ENV_FILE" "INITIAL_ADMIN_PASSWORD" || true)"
BASE_URL="http://127.0.0.1:${WEB_PORT}"

if [[ -z "$ADMIN_PASSWORD" ]]; then
    echo "错误: 冒烟测试需要环境文件中配置 INITIAL_ADMIN_PASSWORD。" >&2
    exit 1
fi

cd "$PROJECT_ROOT"

COMPOSE=(docker compose --env-file "$ENV_FILE")
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

pass() {
    echo "  [PASS] $1"
}

fail() {
    echo "  [FAIL] $1" >&2
    exit 1
}

assert_service_healthy() {
    local svc="$1"
    local cid state health
    cid="$("${COMPOSE[@]}" ps -q "$svc")"
    [[ -n "$cid" ]] || fail "服务 ${svc} 容器不存在"
    state="$(docker inspect --format '{{.State.Status}}' "$cid")"
    health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid")"
    [[ "$state" == "running" && "$health" == "healthy" ]] || fail "服务 ${svc} 状态异常: status=${state}, health=${health}"
}

echo "==> 开始执行容器化全链路冒烟测试（${BASE_URL}）"

# 1. 三个核心容器均为 running + healthy
assert_service_healthy "db"
assert_service_healthy "backend"
assert_service_healthy "web"
pass "1/9 db、backend、web 三个容器均处于 running 且 healthy 状态"

# 2. 后端非 root 用户与 pg_dump 版本兼容性校验
BACKEND_USER="$("${COMPOSE[@]}" exec -T backend id -un | tr -d '\r')"
[[ "$BACKEND_USER" == "appuser" ]] || fail "backend 未以非 root 用户 appuser 运行，当前用户: ${BACKEND_USER}"

PG_DUMP_VER="$("${COMPOSE[@]}" exec -T backend pg_dump --version | tr -d '\r')"
PG_SERVER_VER="$("${COMPOSE[@]}" exec -T db postgres --version | tr -d '\r')"
python3 - "$PG_DUMP_VER" "$PG_SERVER_VER" <<'PY'
import re, sys
dump_raw, srv_raw = sys.argv[1], sys.argv[2]
m1 = re.search(r'(\d+)\.', dump_raw)
m2 = re.search(r'(\d+)\.', srv_raw)
if not m1 or not m2:
    raise SystemExit(f"无法解析版本: pg_dump={dump_raw!r}, postgres={srv_raw!r}")
dump_major, srv_major = int(m1.group(1)), int(m2.group(1))
if dump_major < srv_major:
    raise SystemExit(f"pg_dump 主版本({dump_major}) 小于服务端主版本({srv_major})")
print(f"    版本校验: {dump_raw} | {srv_raw}")
PY
pass "2/9 backend 运行用户为 appuser，且 pg_dump 版本兼容 PostgreSQL 服务端"

# 3. 存活探针 /health
HEALTH_CODE="$(curl -sS -o "${TMP_DIR}/health.json" -w '%{http_code}' "${BASE_URL}/health")"
[[ "$HEALTH_CODE" == "200" ]] || fail "/health 返回 HTTP ${HEALTH_CODE}"
python3 - "${TMP_DIR}/health.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
assert data.get("code") == 200 and data.get("data", {}).get("status") == "ok", data
PY
pass "3/9 GET /health 返回 200 且 data.status == ok"

# 4. 就绪探针 /ready
READY_CODE="$(curl -sS -o "${TMP_DIR}/ready.json" -w '%{http_code}' "${BASE_URL}/ready")"
[[ "$READY_CODE" == "200" ]] || fail "/ready 返回 HTTP ${READY_CODE}"
python3 - "${TMP_DIR}/ready.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
payload = d.get("data", {})
assert d.get("code") == 200, d
assert payload.get("status") == "ready", payload
assert payload.get("database") == "ok", payload
assert payload.get("storage") == "ok", payload
assert payload.get("backup") == "ok", payload
PY
pass "4/9 GET /ready 返回 200，database/storage/backup 均就绪"

# 5. 前端静态首页与 /version.json 防缓存响应头
INDEX_CODE="$(curl -sS -o "${TMP_DIR}/index.html" -w '%{http_code}' "${BASE_URL}/")"
[[ "$INDEX_CODE" == "200" ]] || fail "/ 返回 HTTP ${INDEX_CODE}"
grep -qi '<html' "${TMP_DIR}/index.html" || fail "/ 响应内容不包含 <html"

VER_CODE="$(curl -sS -D "${TMP_DIR}/version.headers" -o "${TMP_DIR}/version.json" -w '%{http_code}' "${BASE_URL}/version.json")"
[[ "$VER_CODE" == "200" ]] || fail "/version.json 返回 HTTP ${VER_CODE}"
python3 - "${TMP_DIR}/version.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
assert "version" in d and "buildTime" in d, d
PY
grep -iq '^cache-control:.*no-cache' "${TMP_DIR}/version.headers" || fail "/version.json 缺少 Cache-Control: no-cache 响应头"
pass "5/9 前端首页 HTML 正常，/version.json 返回合法 JSON 且禁用缓存"

# 6. 管理员登录鉴权与 X-Request-ID 链路头透传
python3 - "$ADMIN_PASSWORD" > "${TMP_DIR}/login_body.json" <<'PY'
import json, sys
print(json.dumps({"username": "admin", "password": sys.argv[1]}))
PY
LOGIN_CODE="$(curl -sS -D "${TMP_DIR}/login.headers" -o "${TMP_DIR}/login.json" -w '%{http_code}' \
    -X POST "${BASE_URL}/api/v1/base/access_token" \
    -H 'Content-Type: application/json' \
    -d @"${TMP_DIR}/login_body.json")"
[[ "$LOGIN_CODE" == "200" ]] || fail "登录接口返回 HTTP ${LOGIN_CODE}: $(cat "${TMP_DIR}/login.json")"
ACCESS_TOKEN="$(python3 - "${TMP_DIR}/login.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
assert d.get("code") == 200, d
tok = d.get("data", {}).get("access_token", "")
assert tok, f"未返回 access_token: {d}"
print(tok)
PY
)"
grep -iq '^x-request-id:' "${TMP_DIR}/login.headers" || fail "登录响应缺少 X-Request-ID 头"
pass "6/9 管理员登录成功，返回 access_token 且透传 X-Request-ID"

# 7. 使用 token 请求头调用服务监控接口
MON_CODE="$(curl -sS -o "${TMP_DIR}/monitor.json" -w '%{http_code}' \
    -H "token: ${ACCESS_TOKEN}" \
    "${BASE_URL}/api/v1/monitor/server")"
[[ "$MON_CODE" == "200" ]] || fail "/api/v1/monitor/server 返回 HTTP ${MON_CODE}: $(cat "${TMP_DIR}/monitor.json")"
python3 - "${TMP_DIR}/monitor.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
db = d.get("data", {}).get("database", {})
assert d.get("code") == 200, d
assert "PostgreSQL" in db.get("version", ""), db
assert "pool" in db, db
PY
pass "7/9 GET /api/v1/monitor/server 正常返回 PostgreSQL 版本与连接池状态"

# 8. 触发在线 pg_dump 备份并校验文件落盘
BACKUP_CODE="$(curl -sS -o "${TMP_DIR}/backup.json" -w '%{http_code}' \
    -X POST "${BASE_URL}/api/v1/backup/create" \
    -H "token: ${ACCESS_TOKEN}" \
    -H 'Content-Type: application/json' \
    -d '{"include_uploads": false}')"
[[ "$BACKUP_CODE" == "200" ]] || fail "/api/v1/backup/create 返回 HTTP ${BACKUP_CODE}: $(cat "${TMP_DIR}/backup.json")"
BACKUP_META="$(python3 - "${TMP_DIR}/backup.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
assert d.get("code") == 200, d
item = d.get("data", {})
# BackupStatus.SUCCESS == 1
assert item.get("status") == 1, item
assert int(item.get("file_size", 0)) > 0, item
assert item.get("file_path") and item.get("filename"), item
print(f"{item['file_path']}|{item['filename']}")
PY
)"
BACKUP_PATH="${BACKUP_META%%|*}"
BACKUP_FILENAME="${BACKUP_META#*|}"
"${COMPOSE[@]}" exec -T backend test -s "$BACKUP_PATH" || fail "备份文件未在容器内落盘或为空: ${BACKUP_PATH}"
pass "8/9 在线 pg_dump 备份成功，文件已落盘: ${BACKUP_FILENAME}"

# 9. 重启 backend 验证优雅停机、幂等种子与持久化
RESTART_SINCE="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
"${COMPOSE[@]}" restart backend >/dev/null

# 轮询等待 backend 重新健康（最多 90 秒）
DEADLINE=$(( $(date +%s) + 90 ))
while true; do
    CID="$("${COMPOSE[@]}" ps -q backend)"
    HEALTH="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$CID")"
    if [[ "$HEALTH" == "healthy" ]]; then
        break
    fi
    if [[ $(date +%s) -ge $DEADLINE ]]; then
        fail "重启后 backend 在 90s 内未恢复 healthy（当前: ${HEALTH}）"
    fi
    sleep 2
done

# 确认重启后 /ready 正常
READY_AFTER="$(curl -sS -o "${TMP_DIR}/ready_after.json" -w '%{http_code}' "${BASE_URL}/ready")"
[[ "$READY_AFTER" == "200" ]] || fail "重启后 /ready 返回 HTTP ${READY_AFTER}"

# 确认重启后日志无未捕获异常，且种子引导幂等跳过
RESTART_LOGS="$("${COMPOSE[@]}" logs --since "$RESTART_SINCE" backend 2>&1)"
if printf '%s' "$RESTART_LOGS" | grep -qE 'Traceback \(most recent call last\)|ERROR    \|'; then
    echo "$RESTART_LOGS" >&2
    fail "backend 重启日志包含未捕获异常或 ERROR 日志"
fi
if ! printf '%s' "$RESTART_LOGS" | grep -q '已存在，跳过'; then
    echo "$RESTART_LOGS" >&2
    fail "backend 重启日志未体现种子引导幂等跳过"
fi

# 确认重启后备份文件及数据库记录依然存在
"${COMPOSE[@]}" exec -T backend test -s "$BACKUP_PATH" || fail "重启后备份文件丢失: ${BACKUP_PATH}"
LIST_CODE="$(curl -sS -o "${TMP_DIR}/backup_list.json" -w '%{http_code}' \
    -H "token: ${ACCESS_TOKEN}" \
    "${BASE_URL}/api/v1/backup/list?filename=${BACKUP_FILENAME}")"
[[ "$LIST_CODE" == "200" ]] || fail "重启后查询备份列表返回 HTTP ${LIST_CODE}"
python3 - "${TMP_DIR}/backup_list.json" "$BACKUP_FILENAME" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
fname = sys.argv[2]
assert d.get("code") == 200 and d.get("total", 0) >= 1, d
assert any(item.get("filename") == fname for item in d.get("data", [])), d
PY
pass "9/9 backend 重启后优雅恢复、种子幂等跳过、备份记录与文件完整持久化"

echo ""
echo "==> 全部 9 项冒烟验收通过！"
