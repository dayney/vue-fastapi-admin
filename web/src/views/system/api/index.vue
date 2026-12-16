<template>
  <PageContainer :title="t('views.api.title')">
    <template #action>
      <el-button
        v-permission="'system:api:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.api.createApi') }}
      </el-button>
      <el-button
        v-permission="'system:api:refresh'"
        type="warning"
        plain
        :loading="refreshing"
        @click="handleRefreshApi"
      >
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
        {{ t('views.api.refreshApi') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="apiManageApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.path"
          clearable
          class="w-52!"
          :placeholder="t('views.api.pathPlaceholder')"
        />
        <el-input
          v-model="queryItems.summary"
          clearable
          class="w-48!"
          :placeholder="t('views.api.summaryPlaceholder')"
        />
        <el-input
          v-model="queryItems.tags"
          clearable
          class="w-44!"
          :placeholder="t('views.api.tagsPlaceholder')"
        />
      </template>

      <el-table-column prop="path" :label="t('views.api.path')" min-width="200" show-overflow-tooltip />
      <el-table-column prop="method" :label="t('views.api.method')" width="110" align="center">
        <template #default="{ row }">
          <el-tag :type="METHOD_TAG_MAP[row.method as HttpMethod] ?? 'info'" size="small" effect="light">
            {{ row.method }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="summary" :label="t('views.api.summary')" min-width="180" show-overflow-tooltip />
      <el-table-column prop="tags" :label="t('views.api.tags')" min-width="130" align="center">
        <template #default="{ row }">
          <el-tag type="info" size="small">{{ row.tags }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="t('common.actions')" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:api:update')"
            type="primary"
            link
            @click="handleEdit(row)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:api:delete')"
            :title="t('common.deleteConfirm')"
            @confirm="handleDelete({ api_id: row.id })"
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
        <el-form-item :label="t('views.api.path')" prop="path">
          <el-input v-model="modalForm.path" clearable :placeholder="t('views.api.pathPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.api.method')" prop="method">
          <el-select v-model="modalForm.method" :placeholder="t('views.api.methodPlaceholder')" class="w-full">
            <el-option
              v-for="method in HTTP_METHODS"
              :key="method"
              :label="method"
              :value="method"
            />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('views.api.summary')" prop="summary">
          <el-input v-model="modalForm.summary" clearable :placeholder="t('views.api.summaryPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.api.tags')" prop="tags">
          <el-input v-model="modalForm.tags" clearable :placeholder="t('views.api.tagsPlaceholder')" />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { apiManageApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import type {
  ApiCreatePayload,
  ApiItem,
  ApiQuery,
  ApiUpdatePayload,
  HttpMethod,
} from '@/types/system'
import { feedback } from '@/utils/feedback'

defineOptions({ name: 'API管理' })

const HTTP_METHODS: readonly HttpMethod[] = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH']

const METHOD_TAG_MAP: Record<HttpMethod, 'primary' | 'success' | 'warning' | 'danger'> = {
  GET: 'primary',
  POST: 'success',
  PUT: 'warning',
  PATCH: 'warning',
  DELETE: 'danger',
}

interface ApiFormModel {
  id?: number
  path: string
  method: HttpMethod
  summary: string
  tags: string
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<ApiItem> | null>(null)
const queryItems = ref<ApiQuery>({})
const refreshing = ref(false)

// ⚠️ [Bug Fix] 原逻辑在编辑回调中访问不存在的 row.roles.map(...) 导致运行时崩溃
// 修复：直接使用强类型 handleEdit(row) 回填，彻底移除冗余错误代码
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
} = useCrud<ApiFormModel, ApiCreatePayload, ApiUpdatePayload, { api_id: number }>({
  name: () => t('views.api.entityName'),
  initForm: () => ({
    path: '',
    method: 'GET',
    summary: '',
    tags: '',
  }),
  doCreate: apiManageApi.create,
  doUpdate: apiManageApi.update,
  doDelete: apiManageApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const formRules = computed<FormRules>(() => ({
  path: [{ required: true, message: t('views.api.pathRequired'), trigger: 'blur' }],
  method: [{ required: true, message: t('views.api.methodRequired'), trigger: 'change' }],
  summary: [{ required: true, message: t('views.api.summaryRequired'), trigger: 'blur' }],
  tags: [{ required: true, message: t('views.api.tagsRequired'), trigger: 'blur' }],
}))

async function handleRefreshApi(): Promise<void> {
  await feedback.confirm(t('views.api.refreshConfirm'))
  refreshing.value = true
  try {
    const res = await apiManageApi.refresh()
    feedback.message.success(res.msg || t('views.api.refreshSuccess'))
    await tableRef.value?.handleSearch()
  } finally {
    refreshing.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
