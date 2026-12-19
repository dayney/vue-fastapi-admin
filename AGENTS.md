# vue-fastapi-admin 全栈项目规范

> 本文件为 Antigravity / AI Agent 根目录自动加载规则。开发或修改任意模块前必须遵守本规范；详细全栈设计参考 [STYLE.md](./.gemini/STYLE.md)。
>
> - **后端开发**（`app/`）：同时加载 [app/AGENTS.md](./app/AGENTS.md)，新增模块执行 `.agents/skills/new-backend-module/SKILL.md`。
> - **前端开发**（`web/`）：同时加载 [web/AGENTS.md](./web/AGENTS.md)，新增页面执行 `.agents/skills/new-admin-page/SKILL.md`。

## 1. 全栈架构与技术栈白名单

- **后端（`app/`）**：Python >= 3.11 + FastAPI >= 0.115 + Uvicorn + Pydantic v2 + SQLAlchemy 2.0 异步会话（`AsyncSession`）+ `asyncpg` + Alembic + PyJWT + `pwdlib[argon2]` + Loguru + Ruff + pytest / `httpx`。
- **前端（`web/`）**：Node >= 22.12 + pnpm >= 10 + Vue 3.5 + TypeScript 6（`~6.0.3`）+ Vite 8 + Element Plus 2.14 + Tailwind CSS v4 + Pinia 4 + Vue Router 5 + `@iconify/vue` + Vitest 5 + ESLint 10（全量固定简体中文，无多语言）。
- **API 契约**：所有接口统一挂在 `/api/v1` 下，响应信封固定为 `{ code, msg, data }`；分页查询使用 `page` / `page_size`，返回 `total` 与 `data` 数组。
- **RBAC 权限模型**：动态菜单、页面控件（`v-permission` / `hasPerm`）与接口路由共用细粒度权限标识（如 `system:api:create`）；新增菜单或按钮权限需同步考虑 `app/seeds/menu_seed.py` 的幂等初始化。

## 2. 全局红线

- **先查后改，Fail-Fast**：严禁凭猜测编造字段名或接口路径；禁止静默兜底与生吞异常；禁止对可信内部回调参数做冗余判空。
- **禁止跨栈污染**：修改前端需求时不得擅自改动后端逻辑或种子数据，修改后端需求时亦不得随意改动前端代码，除非明确要求全栈联调。
- **按目录加载规则与 Skill**：新建后端模块必须执行 `.agents/skills/new-backend-module/SKILL.md`；新建前端管理页面必须执行 `.agents/skills/new-admin-page/SKILL.md`。
- **Git 提交**：提交代码必须严格遵守 `cz-git` 格式：`<type>(<scope>): <emoji> <subject>`，未获明确指示不得执行 `git push`。

## 3. 验证命令

- **后端（仓库根目录）**：`make check && make test`；数据库迁移与种子初始化：`make migrate m="..."`、`make upgrade`、`make seed`。
- **前端（`web/` 目录）**：`pnpm check:tokens && pnpm typecheck && pnpm lint && pnpm test && pnpm build`。
