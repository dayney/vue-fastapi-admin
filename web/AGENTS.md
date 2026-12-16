# vue-fastapi-admin 前端开发铁律（web/）

> 本文件位于 `web/` 目录，在编辑前端代码时自动生效。凡涉及新增后台页面或 CRUD 组件，**必须**同步遵循 `.agents/skills/new-admin-page/SKILL.md` 的标准化流程与代码模板。

## 1. 前端技术栈唯一白名单

本项目前端代码**只能**使用以下已选型技术栈与库版本（来自 [package.json](./package.json)）：

- **基础环境**：Node >= 22.12 + `pnpm >= 10` + Vite 8（`^8.4.4`）
- **核心框架**：Vue 3.5（`<script setup lang="ts">`）+ TypeScript `~6.0.3`（锁定 6.x 以兼容 `vue-tsc@3.4.2` 与 `typescript-eslint`）
- **UI 组件库**：**Element Plus 2.14**（通过 `unplugin-vue-components` 按需自动导入 `el-*` 组件）
- **样式引擎**：**Tailwind CSS v4**（`src/styles/main.css` + `src/styles/tokens.css` 语义化 Design Token，纯 CSS 零预处理器）
- **状态、路由与国际化**：Pinia 4 + Vue Router 5 + Vue I18n 11
- **图标与工具**：`@iconify/vue`（封装于 `AppIcon.vue`）+ `@vueuse/core` + `axios`（统一封装于 `@/api/request.ts`）
- **质量与测试**：ESLint 10 + `vue-tsc` + Vitest 5 + `pnpm check:tokens`

## 2. UI 场景 → 合法组件与样式选型表

编写任何新页面时，必须按以下映射选型，严禁用原生 HTML 控件替代组件库：

| UI 场景 | 唯一合法选型 | 所属技术栈 |
| :--- | :--- | :--- |
| **页面外壳与标题栏** | `@/components/page/PageContainer.vue` | 项目封装 |
| **分页 / 树形列表与检索条** | `@/components/crud/CrudTable.vue` + `<el-table-column>` | 项目封装 + Element Plus 2.14 |
| **新增 / 编辑弹窗与抽屉** | `@/components/crud/CrudDialog.vue` / `<el-drawer>` | 项目封装 + Element Plus 2.14 |
| **表单与输入控件** | `<el-form>` + `<el-input>` / `<el-select>` / `<el-switch>` / `<el-date-picker>` / `<el-radio-group>` | Element Plus 2.14 |
| **树形下拉选择器** | `@/components/form/AppTreeSelect.vue`（封装 `ElTreeSelect`） | 项目封装 |
| **按钮 / 标签 / 确认气泡** | `<el-button>` / `<el-tag>` / `<el-popconfirm>` | Element Plus 2.14 |
| **图标与图标选择器** | `<AppIcon icon="..." size="..." />` / `IconPicker.vue` | `@iconify/vue` |
| **布局、间距、配色与字号** | Tailwind CSS v4 原子布局类 + 下表 Design Token 语义类 | Tailwind CSS v4 |

## 3. 架构红线（由 `check:tokens` 与 ESLint 强拦截）

1. **禁止手搓原生表格/表单/弹窗与 SCSS**：`src/views/**/*.vue` 禁止使用原生 `<table>`、`<input>`、`<select>`、`<textarea>`、`<dialog>`；所有 `.vue` 文件强制 `<script setup lang="ts">` 且禁止 `<style lang="scss|less|stylus">`。
2. **禁止硬编码颜色与字号**：除 `src/styles/tokens.css` 与 `src/styles/main.css` 外，任何 `.vue` / `.ts` / `.css` 中严禁出现 `#hex`、`rgb()` / `rgba()` / `hsl()` / `oklch()` 等原始色值、`font-size`、`px` 字号、以及 Tailwind 默认调色板（如 `bg-blue-500`）或默认字号类（如 `text-sm`）。
3. **禁止绕过封装层与统一图标体系**：
   - `src/views/`、`src/layout/`、`src/composables/` 禁止直接从 `element-plus` 导入 `ElMessage`、`ElMessageBox`、`ElNotification`，统一使用 `@/utils/feedback`；
   - `src/views/` 禁止直接导入 `axios`，统一调用 `@/api` 模块；
   - 业务页面禁止裸用 `<el-tree-select>`，统一使用 `AppTreeSelect.vue`；
   - 禁止导入 `@element-plus/icons-vue`，图标统一走 `AppIcon.vue`。
4. **禁止裸写业务文案与重复 DOM**：所有用户可见文本必须走 `useI18n()`（`t('...')`），并同步维护 `src/i18n/locales/zh-CN.json` 与 `en-US.json`；相同结构的卡片/Tab/按钮组必须抽离常量数组循环渲染。

## 4. Design Token 语义类速查表（来自 `src/styles/main.css` `@theme`）

由于 `src/styles/main.css` 通过 `--color-*: initial;` 与 `--text-*: initial;` 清空了 Tailwind 默认色板与字号，**只能**使用以下语义类：

| 类别 | 可用语义类 |
| :--- | :--- |
| **背景与表面** | `bg-canvas`、`bg-surface`、`bg-subtle`、`bg-elevated` |
| **状态底色** | `bg-primary`、`bg-primary-soft`、`bg-success`、`bg-success-soft`、`bg-warning`、`bg-warning-soft`、`bg-danger`、`bg-danger-soft`、`bg-info`、`bg-info-soft` |
| **文字颜色** | `text-fg`、`text-fg-secondary`、`text-fg-muted`、`text-fg-inverse`、`text-primary`、`text-success`、`text-warning`、`text-danger`、`text-info` |
| **边框与阴影** | `border-default`、`border-border-subtle`、`border-primary`、`shadow-card`、`shadow-elevated` |
| **排版字号** | `text-caption`(12px)、`text-body`(14px)、`text-subtitle`(16px)、`text-title`(18px)、`text-heading`(20px)、`text-display`(24px)、`text-hero`(36px) |
| **图标尺寸** | `AppIcon` 的 `size` 属性：`xs` \| `sm` \| `md` \| `lg` \| `xl` \| `illustration` |

## 5. 强制复用的核心组合式与工具

| 模块 | 路径 | 用途与关键约定 |
| :--- | :--- | :--- |
| **CRUD 状态机** | `@/composables/useCrud.ts` | 返回 `modalVisible`、`modalTitle`、`modalLoading`、`modalForm`、`bindModalFormRef`、`handleAdd`、`handleEdit`、`handleView`、`handleSave`、`handleDelete` |
| **表格 Ref 类型** | `@/types/crud.ts` | `ref<CrudTableExpose<TRow> \| null>(null)`，调用 `handleSearch()` / `reload()` |
| **消息与确认** | `@/utils/feedback.ts` | `feedback.message.{success,error,warning,info}`、`feedback.confirm`、`feedback.notification`、`feedback.progress` |
| **权限控制** | `@/composables/usePermission.ts` & `@/directives/permission.ts` | 模板权限用 `v-permission="'code'"` 或 `hasPerm('code')` |

## 6. 黄金参考样本（编写新页面前先对齐）

- **标准列表 CRUD**：[api/index.vue](./src/views/system/api/index.vue)
- **左树右表 + 分页联动**：[user/index.vue](./src/views/system/user/index.vue)
- **树形表格 + 抽屉配置**：[menu/index.vue](./src/views/system/menu/index.vue) 与 [PageControlsDrawer.vue](./src/views/system/menu/components/PageControlsDrawer.vue)
- **多 Tab 权限矩阵 + 树节点勾选**：[role/authorize/index.vue](./src/views/system/role/authorize/index.vue) 与 [constants.ts](./src/views/system/role/authorize/constants.ts)

## 7. 提交前强制验证序列

每次修改前端代码后，必须在 `web/` 目录下依次跑通全部 5 项检查（0 error，0 skipped）：

```bash
pnpm check:tokens && pnpm typecheck && pnpm lint && pnpm test && pnpm build
```
