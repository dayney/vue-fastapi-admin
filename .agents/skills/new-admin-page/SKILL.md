---
name: new-admin-page
description: 在 vue-fastapi-admin 中新建或重构后台管理页面、CRUD 列表页、树形配置页或业务表单弹窗时使用。强制对齐 Vue 3.5 + TypeScript 6 + Element Plus 2.14 + Tailwind CSS v4 + Design Token + useCrud + i18n 规范。
---

# 新建后台管理页面标准流程（vue-fastapi-admin）

> 适用场景：在本项目 `web/src/views/` 下新增或改写任何后台管理页面、列表 CRUD、抽屉/弹窗组件。执行前需已阅读 [web/AGENTS.md](../../../web/AGENTS.md)。

## 一、强制 6 步开发流水线

1. **核对后端契约（先查后写）**
   - 先到后端 `app/api/v1/` 与 `app/schemas/` 核对真实的请求路径、查询参数名（如 `page` / `page_size`）、响应结构（`{ code, msg, data }`）及权限标识字符串，严禁猜字段。
2. **定义强类型模型与 API 模块**
   - 在 `web/src/types/system.ts`（或独立领域类型文件）声明 `Item`、`Query`、`CreatePayload`、`UpdatePayload`，禁止使用 `any`。
   - 在 `web/src/api/` 新建或扩充接口模块，并在 `web/src/api/index.ts` 统一导出（业务视图禁止直接导入 `axios`）。
3. **补齐双语国际化文案**
   - 在 `web/src/i18n/locales/zh-CN.json` 与 `en-US.json` 对称新增 `views.<module>.*` 键（`tests/i18n-locale.spec.ts` 会校验双语键结构完整性）。
   - 模板与脚本中所有可见文案一律使用 `t('...')`，严禁硬编码中英文字符串。
4. **严格按当前技术栈（Element Plus 2.14 + Tailwind CSS v4）拼装页面**
   - 根据页面形态对照黄金样本：
     - 标准分页 CRUD：`web/src/views/system/api/index.vue`
     - 左树右表联动：`web/src/views/system/user/index.vue`
     - 树形表格 + 抽屉：`web/src/views/system/menu/index.vue`
     - 复杂多 Tab 授权：`web/src/views/system/role/authorize/index.vue`
   - **组件选型**：页面容器用 `PageContainer`，表格用 `CrudTable` + `el-table-column`，弹窗/抽屉用 `CrudDialog` / `el-drawer`，表单控件全部使用 Element Plus 2.14（`el-form`、`el-input`、`el-select`、`el-switch`、`el-button`、`el-tag`、`el-popconfirm`），树形选择用 `AppTreeSelect.vue`；**严禁手搓原生 `<table>` / `<input>` / `<select>` / `<textarea>` / `<dialog>`**。
   - **样式与脚本**：必须使用 `<script setup lang="ts">`；布局和间距全部使用 Tailwind CSS v4 原子类与 Design Token 语义类，优先零 `<style>` 块，禁止使用 SCSS / Less / Stylus 预处理器。
   - **图标与反馈**：图标一律走 `<AppIcon icon="..." size="sm|md|..." />`，禁止导入 `@element-plus/icons-vue`；消息和确认一律走 `@/utils/feedback`。
   - 存在相同结构但数据不同的标签、列配置、卡片或按钮组时，抽离为常量数组循环渲染，避免重复 DOM。
5. **对接动态路由与按钮权限**
   - 页面需显式声明 `defineOptions({ name: '...' })` 以配合标签页与 `KeepAlive`。
   - 操作按钮使用 `v-permission="'module:resource:action'"` 或 `hasPerm('...')`。
   - 如需在后端默认初始化新菜单或按钮，按 `app/AGENTS.md` 与 `new-backend-module` 同步维护 `app/seeds/menu_seed.py`。
6. **执行 5 项全量门禁校验**
   - 必须全部通过才可交付，不允许跳过或放宽断言。

## 二、标准 CRUD 页面代码模板

```vue
<template>
  <PageContainer :title="t('views.demo.title')">
    <template #action>
      <el-button
        v-permission="'system:demo:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.demo.create') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="demoApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.keyword"
          clearable
          class="w-52!"
          :placeholder="t('views.demo.keywordPlaceholder')"
        />
      </template>

      <el-table-column prop="name" :label="t('views.demo.name')" min-width="180" show-overflow-tooltip />
      <el-table-column :label="t('common.actions')" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:demo:update')"
            type="primary"
            link
            @click="handleEdit(row)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:demo:delete')"
            :title="t('common.deleteConfirm')"
            @confirm="handleDelete({ id: row.id })"
          >
            <template #reference>
              <el-button type="danger" link>
                {{ t('common.delete') }}
              </el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </CrudTable>

    <CrudDialog
      v-model:visible="modalVisible"
      :title="modalTitle"
      :loading="modalLoading"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="100px"
      >
        <el-form-item :label="t('views.demo.name')" prop="name">
          <el-input v-model="modalForm.name" clearable :placeholder="t('views.demo.namePlaceholder')" />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { demoApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import type { DemoCreatePayload, DemoItem, DemoQuery, DemoUpdatePayload } from '@/types/system'

defineOptions({ name: '示例管理' })

interface DemoFormModel {
  id?: number
  name: string
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<DemoItem> | null>(null)
const queryItems = ref<DemoQuery>({})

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
} = useCrud<DemoFormModel, DemoCreatePayload, DemoUpdatePayload, { id: number }>({
  name: () => t('views.demo.entityName'),
  initForm: () => ({ name: '' }),
  doCreate: demoApi.create,
  doUpdate: demoApi.update,
  doDelete: demoApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t('views.demo.nameRequired'), trigger: 'blur' }],
}))

onMounted(() => {
  tableRef.value?.handleSearch()
})
</script>
```

## 三、常见违规自检清单（交付前必查）

- [ ] 样式类只使用 Design Token 语义类（`bg-surface`、`text-fg`、`text-body`、`border-default` 等）与 Tailwind CSS v4 原子布局类，无任何原始色值、字号、SCSS/Less 或默认调色板/字号类。
- [ ] 使用 `<script setup lang="ts">`，表单/表格/弹窗全部使用 Element Plus 2.14 + 项目封装组件，无手搓原生 `<table>`/`<input>`/`<select>`/`<textarea>`/`<dialog>`。
- [ ] 需要反馈提示时从 `@/utils/feedback` 导入，未在页面中直接导入 `ElMessage` / `ElMessageBox` / `ElNotification`，且未直接导入 `axios`。
- [ ] 需要树形下拉框时使用 `AppTreeSelect.vue`，未使用 `<el-tree-select>`。
- [ ] 需要图标时使用 `<AppIcon icon="..." size="sm|md|..." />`，未导入 `@element-plus/icons-vue`。
- [ ] 新增文案同时存在于 `zh-CN.json` 与 `en-US.json`，无裸字符串。
- [ ] 在 `web/` 目录下执行并通过以下完整检查链：

```bash
pnpm check:tokens && pnpm typecheck && pnpm lint && pnpm test && pnpm build
```
