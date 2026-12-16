#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== [1/2] 运行后端双 Token 鉴权与刷新自动化测试 ==="
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v

echo ""
echo "=== [2/2] 运行前端 Axios 401 无感刷新拦截器自动化测试 ==="
node --test web/tests/refresh-interceptor.test.mjs

echo ""
echo "✅ 全部自动化测试通过"
