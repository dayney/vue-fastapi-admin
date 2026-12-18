# Build configuration
# -------------------

APP_NAME := `sed -n 's/^ *name.*=.*"\([^"]*\)".*/\1/p' pyproject.toml`
APP_VERSION := `sed -n 's/^ *version.*=.*"\([^"]*\)".*/\1/p' pyproject.toml`
GIT_REVISION = `git rev-parse HEAD`

# Introspection targets
# ---------------------

.PHONY: help
help: header targets

.PHONY: header
header:
	@echo "\033[34mEnvironment\033[0m"
	@echo "\033[34m---------------------------------------------------------------\033[0m"
	@printf "\033[33m%-23s\033[0m" "APP_NAME"
	@printf "\033[35m%s\033[0m" $(APP_NAME)
	@echo ""
	@printf "\033[33m%-23s\033[0m" "APP_VERSION"
	@printf "\033[35m%s\033[0m" $(APP_VERSION)
	@echo ""
	@printf "\033[33m%-23s\033[0m" "GIT_REVISION"
	@printf "\033[35m%s\033[0m" $(GIT_REVISION)
	@echo "\n"

.PHONY: targets
targets:
	@echo "\033[34mDevelopment Targets\033[0m"
	@echo "\033[34m---------------------------------------------------------------\033[0m"
	@perl -nle'print $$& if m{^[a-zA-Z_-]+:.*?## .*$$}' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-22s\033[0m %s\n", $$1, $$2}'

# Development targets
# -------------

.PHONY: install
install: ## Install dependencies
	uv sync --dev

.PHONY: run
run: start

.PHONY: start
start: ## Starts the server
	uv run python run.py

# Check, lint and format targets
# ------------------------------

.PHONY: check
check: ## Dry-run code formatter and linter
	uv run ruff format --check . && uv run ruff check .

.PHONY: lint
lint: ## Run ruff format check and lint
	uv run ruff format --check . && uv run ruff check .

.PHONY: format
format: ## Run code formatter and linter fixes
	uv run ruff format . && uv run ruff check --fix .

.PHONY: test
test: ## Run the test suite
	uv run pytest -vv -s --cache-clear ./

.PHONY: clean-db
clean-db: ## 删除旧 migrations 文件夹和 db.sqlite3*
	find . -type d -name "migrations" -exec rm -rf {} +
	rm -f db.sqlite3 db.sqlite3-journal db.sqlite3-shm db.sqlite3-wal

.PHONY: migrate
migrate: ## 生成 Alembic 数据库迁移文件 (用法: make migrate m="描述")
	uv run alembic revision --autogenerate -m "$(m)"

.PHONY: upgrade
upgrade: ## 应用 Alembic 数据库迁移
	uv run alembic upgrade head

.PHONY: seed
seed: ## 幂等初始化默认超管、菜单、API 与角色种子数据
	uv run python -m app.seeds.bootstrap

.PHONY: seed-sync
seed-sync: ## 增量同步存量数据库系统菜单、API、字典、参数与内置任务
	uv run python -m app.seeds.bootstrap --sync-system
