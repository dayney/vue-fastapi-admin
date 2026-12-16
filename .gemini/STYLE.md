# Vue FastAPI Admin — 代码规范与工程指南

> 前后端分离 RBAC 后台平台：FastAPI >=0.115 + SQLAlchemy 2.0 (AsyncSession) + Vue 3.5 + TypeScript 6 + Vite 8 + Element Plus 2.14 + Tailwind CSS v4。

## 技术栈速览
- **后端**：Python >=3.11（`uv sync --dev`）、FastAPI >=0.115、Pydantic >=2.10、SQLAlchemy 2.0 (`AsyncSession`) + `asyncpg`、Alembic、PyJWT、Argon2 (`pwdlib[argon2]`)、Loguru、Ruff（行宽 120）、`pytest`。
- **前端**：Node >=22.12（`pnpm >=10`）、Vue 3.5（`<script setup lang="ts">`）、TypeScript 6（`~6.0.3`，开启 `strict` + `strictTemplates`）、Vite 8 (`Rolldown`)、Element Plus 2.14、Tailwind CSS v4（`@tailwindcss/vite`）、Pinia 4（Setup Store）、Vue Router 5、Vue I18n 11（Composition API）、`@iconify/vue` + `unplugin-icons`、Axios、VueUse 15、Vitest 5、ESLint 10（Flat Config）。

## 硬性规则（提炼自真实代码）
1. **统一响应结构**：后端接口必须返回 `Success` / `Fail` / `SuccessExtra`（[app/schemas/base.py](file:///Users/krui/git/work/vue-fastapi-admin/app/schemas/base.py)），前端拦截器（[web/src/api/request.ts](file:///Users/krui/git/work/vue-fastapi-admin/web/src/api/request.ts)）严格校验 `data?.code === 200`，非 200 立即 reject 并弹出错误提示。
2. **自定义鉴权头与双 Token 无感刷新**：前后端约定使用请求头 `token`（而非 `Authorization: Bearer`）传递 JWT；`401` 过期时通过单飞锁 `refreshPromise` 调 `/base/refresh_token` 自动刷新并透明重放并发请求。
3. **双层权限规范（接口 + 页面控件）**：
   - 后端接口权限标识格式为 `"{method.lower()}{path}"`（如 `post/api/v1/user/create`），全部业务接口使用 Query 或 Body 传参，**禁止动态路径参数**（如 `/user/{id}`），以便 `PermissionControl` 按 `request.url.path` 精确匹配；
   - 前端页面控件（`button` / `tab`）使用冒号分段权限码（如 `system:user:create`、`system:role:tab:menu`），通过 `v-permission` 或 `usePermission().hasPerm()` 控制，并同步受后端 `PERMS_PATTERN` 正则约束。
4. **模型注册与序列化**：新增 SQLAlchemy 模型必须在 [app/models/__init__.py](file:///Users/krui/git/work/vue-fastapi-admin/app/models/__init__.py) 导出；返回 ORM 实例给 `Success()` 前必须经 `orm_to_dict()` 序列化，禁止直接传入 ORM 对象。
5. **Design Token 三层硬门禁（强制）**：
   - 全站原始色值（主色 `#2563EB`、暗黑 `#3B82F6`）与排版字号仅允许定义于单一真相源 [web/src/styles/tokens.css](file:///Users/krui/git/work/vue-fastapi-admin/web/src/styles/tokens.css)；
   - [web/src/styles/main.css](file:///Users/krui/git/work/vue-fastapi-admin/web/src/styles/main.css) 在 `@theme` 中声明 `--color-*: initial; --text-*: initial;`，物理禁用 Tailwind 默认调色板与字号，仅暴露语义类（`bg-canvas`/`bg-surface`/`bg-subtle`/`text-fg`/`text-primary`/`text-body` 等）；
   - [web/scripts/check-design-tokens.mjs](file:///Users/krui/git/work/vue-fastapi-admin/web/scripts/check-design-tokens.mjs) 强绑于 `pnpm lint` 与 `pnpm build`，拦截一切十六进制色值、`rgb/rgba/hsl/oklch/color-mix`、硬编码 `font-size`/`fontSize`、`text-[14px]` 任意字号及 Tailwind 原生调色板/默认字号残留类名；
   - 图标统一使用 [AppIcon.vue](file:///Users/krui/git/work/vue-fastapi-admin/web/src/components/icon/AppIcon.vue)（语义 `size="xs|sm|md|lg|xl"` + `currentColor`），兼容后端下发的 Iconify 字符串与本地 `custom:*` SVG。
6. **100% 双语国际化规范**：所有界面文案与表单校验错误必须接入 [zh-CN.json](file:///Users/krui/git/work/vue-fastapi-admin/web/src/i18n/locales/zh-CN.json) 与 [en-US.json](file:///Users/krui/git/work/vue-fastapi-admin/web/src/i18n/locales/en-US.json)（由 `tests/i18n-locale.spec.ts` 强制校验双语键名 100% 对称），默认语言统一为 `'zh-CN'` 并通过 `<el-config-provider>` 联动 Element Plus Locale，热切换无需刷新整页。
7. **前端组件与状态约定**：
   - 业务视图置于 `web/src/views/<模块>/index.vue`（与数据库 `Menu.component` 严格映射）；
   - 表格页面统一采用 `useCrud` + `CrudTable`（声明式 `<el-table-column>`）+ `CrudDialog` + `PageContainer`；树形选择器统一复用 `AppTreeSelect`；
   - 重复卡片、Tab、枚举选项一律抽离为顶层 `const` 常量数组配合 `v-for` 渲染；
   - 全局消息、确认框与顶部进度条统一显式导入 `feedback`（[web/src/utils/feedback.ts](file:///Users/krui/git/work/vue-fastapi-admin/web/src/utils/feedback.ts)），禁止向 `window` 挂载隐式全局变量。
8. **代码格式化与验证门禁**：
   - 后端：`make check`（`ruff format --check` + `ruff check`）与 `make test`（`pytest`）；
   - 前端：`pnpm check:tokens`、`pnpm typecheck`（`vue-tsc -b --noEmit`）、`pnpm lint`、`pnpm test`（`vitest run`）、`pnpm build`。

## 标准代码模板

### 后端新增业务接口 (`app/api/v1/<mod>/<mod>.py`)
```python
@router.get("/list", summary="查看列表")
async def list_items(
    page: int = Query(1, description="页码"),
    page_size: int = Query(10, description="每页数量"),
    session: AsyncSession = Depends(get_session),
):
    total, objs = await item_controller.list(session, page=page, page_size=page_size)
    data = [orm_to_dict(obj) for obj in objs]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)
```
挂载到 [app/api/v1/__init__.py](file:///Users/krui/git/work/vue-fastapi-admin/app/api/v1/__init__.py)：`v1_router.include_router(mod_router, prefix="/mod", dependencies=[DependPermission])`，并在模块 `__init__.py` 设置 `tags=["模块名"]`（供 `refresh_api` 读取）。

### 前端新增 CRUD 管理页 (`web/src/views/.../index.vue`)
```typescript
const tableRef = ref<CrudTableExpose<Item> | null>(null)
const queryItems = ref<ItemQuery>({})

const {
  modalVisible,
  modalTitle,
  modalLoading,
  modalForm,
  bindModalFormRef,
  handleAdd,
  handleEdit,
  handleSave,
  handleDelete,
} = useCrud<ItemFormModel, ItemCreatePayload, ItemUpdatePayload, { id: number }>({
  name: () => t('views.mod.entityName'),
  initForm: () => ({ name: '' }),
  doCreate: modApi.create,
  doUpdate: modApi.update,
  doDelete: modApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})
```
模板表单需绑定 `:ref="bindModalFormRef"`（避免 `noUnusedLocals` 误报未引用）与声明式 `<el-table-column>`。

## 异步与后台任务模式
- [app/core/bgtask.py](file:///Users/krui/git/work/vue-fastapi-admin/app/core/bgtask.py) + `BackGroundTaskMiddleware` 支持通过 `await BgTasks.add_task(fn, *args)` 在响应发送后执行异步任务（如写审计日志）。

## 常见踩坑清单
- **TypeScript 7 暂不可直接替代 TS 6**：npm `typescript@7.x`（Go 原生 `tsgo`）移除了 `./lib/tsc`，当前版本的 `vue-tsc@3.4.2` 与 `typescript-eslint@8.x` 均不支持 TS 7，前端须锁定 `typescript@~6.0.3`。
- **`ElTreeSelect` 严格模板兼容**：Element Plus 2.14 的 `ElTreeSelect` `.d.ts` 未声明 `update:modelValue` 事件，在 `strictTemplates: true` 下请统一使用封装组件 [AppTreeSelect.vue](file:///Users/krui/git/work/vue-fastapi-admin/web/src/components/form/AppTreeSelect.vue)。
- **`v-for` 内的组件 `ref`**：在 `<el-tab-pane v-for="...">` 等循环体内不要直接写字符串 `ref="xxx"`（Vue 3 会将其包装为数组），应使用函数绑定 `:ref="bindXxxRef"`。
- **Vite 开发代理与预构建**：[web/vite.config.ts](file:///Users/krui/git/work/vue-fastapi-admin/web/vite.config.ts) 代理 `target` 必须指向后端 `http://127.0.0.1:9999`；新增常用 Element Plus 组件样式时建议同步补入 `optimizeDeps.include`，避免开发期切页触发依赖重优化重载闪屏。
- **`CrudTable` 分页字段**：分页参数固定使用下划线 `page_size`（非 `pageSize`），以对齐后端 Query 参数。
- **动态路由刷新**：修改后端路由后需在 API 管理页点击「刷新 API」或调用 `POST /api/v1/api/refresh`，否则 `api` 表不会自动更新。
- **本地命令规范**：后端安装依赖使用 `uv sync --dev`（不可用 `uv add pyproject.toml`）；前端初始化后可在 [web/pnpm-workspace.yaml](file:///Users/krui/git/work/vue-fastapi-admin/web/pnpm-workspace.yaml) 管理 `allowBuilds`。

## 已知技术债务（待后续评估）
- 🔴 **安全**：[app/core/dependency.py](file:///Users/krui/git/work/vue-fastapi-admin/app/core/dependency.py#L52) 存在 `token == "dev"` 开发快捷分支（上线前需按环境变量严格关闭或移除）；[app/settings/config.py](file:///Users/krui/git/work/vue-fastapi-admin/app/settings/config.py) 默认 `SECRET_KEY` 需在生产环境覆盖。
- 🟡 **接口契约**：`/api/v1/base/userinfo`（[app/api/v1/base/base.py](file:///Users/krui/git/work/vue-fastapi-admin/app/api/v1/base/base.py#L56-L62)）序列化当前用户时未携带 `roles`，而 `/api/v1/user/update`（[app/api/v1/users/users.py](file:///Users/krui/git/work/vue-fastapi-admin/app/api/v1/users/users.py#L94)）会按传入 `role_ids` 全量覆盖角色；建议后续为个人中心单独提供不覆盖角色的自助资料更新接口，或在 `/base/userinfo` 补充 `m2m_fields=["roles"]`。
