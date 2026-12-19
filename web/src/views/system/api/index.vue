<template>
  <PageContainer title="API 管理">
    <template #action>
      <el-button
        v-permission="'system:api:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        新建 API
      </el-button>
      <el-button
        v-permission="'system:api:refresh'"
        type="warning"
        plain
        :loading="refreshing"
        @click="handleRefreshApi"
      >
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
        刷新 API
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
          placeholder="请输入 API 路径，例如 /api/v1/user/list"
        />
        <el-input
          v-model="queryItems.summary"
          clearable
          class="w-48!"
          placeholder="请输入 API 简介"
        />
        <el-input
          v-model="queryItems.tags"
          clearable
          class="w-40!"
          placeholder="请输入标签分组，例如 User"
        />
        <el-select
          v-model="queryItems.is_public"
          clearable
          class="w-36!"
          placeholder="鉴权类型"
        >
          <el-option label="免权限" :value="true" />
          <el-option label="需鉴权" :value="false" />
        </el-select>
      </template>

      <el-table-column prop="path" label="API 路径" min-width="200" show-overflow-tooltip />
      <el-table-column prop="method" label="请求方式" width="110" align="center">
        <template #default="{ row }">
          <el-tag :type="METHOD_TAG_MAP[row.method as HttpMethod] ?? 'info'" size="small" effect="light">
            {{ row.method }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="summary" label="API 简介" min-width="180" show-overflow-tooltip />
      <el-table-column prop="tags" label="标签分组" min-width="130" align="center">
        <template #default="{ row }">
          <el-tag type="info" size="small">{{ row.tags }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="免权限访问" width="110" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_public ? 'success' : 'info'" size="small">
            {{ row.is_public ? '免权限' : '需鉴权' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:api:update')"
            type="primary"
            link
            @click="handleEdit(row)"
          >
            编辑
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:api:delete')"
            title="确定删除该记录吗？"
            @confirm="handleDelete({ api_id: row.id })"
          >
            <template #reference>
              <el-button type="danger" link>
                删除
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
        <el-form-item label="API 路径" prop="path">
          <el-input v-model="modalForm.path" clearable placeholder="请输入 API 路径，例如 /api/v1/user/list" />
        </el-form-item>
        <el-form-item label="请求方式" prop="method">
          <el-select v-model="modalForm.method" placeholder="请选择请求方式" class="w-full">
            <el-option
              v-for="method in HTTP_METHODS"
              :key="method"
              :label="method"
              :value="method"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="API 简介" prop="summary">
          <el-input v-model="modalForm.summary" clearable placeholder="请输入 API 简介" />
        </el-form-item>
        <el-form-item label="标签分组" prop="tags">
          <el-input v-model="modalForm.tags" clearable placeholder="请输入标签分组，例如 User" />
        </el-form-item>
        <el-form-item label="免权限访问" prop="is_public">
          <el-switch
            :model-value="modalForm.is_public"
            @change="(val) => (modalForm.is_public = Boolean(val))"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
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
  is_public: boolean
}

const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<ApiItem> | null>(null)
const queryItems = ref<ApiQuery>({})
const refreshing = ref(false)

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
  name: () => 'API',
  initForm: () => ({
    path: '',
    method: 'GET',
    summary: '',
    tags: '',
    is_public: false,
  }),
  doCreate: apiManageApi.create,
  doUpdate: apiManageApi.update,
  doDelete: apiManageApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const formRules = computed<FormRules>(() => ({
  path: [{ required: true, message: '请输入 API 路径', trigger: 'blur' }],
  method: [{ required: true, message: '请选择请求方式', trigger: 'change' }],
  summary: [{ required: true, message: '请输入 API 简介', trigger: 'blur' }],
  tags: [{ required: true, message: '请输入标签分组', trigger: 'blur' }],
}))

async function handleRefreshApi(): Promise<void> {
  await feedback.confirm('此操作将扫描后端路由并全量同步 API 列表，确认继续吗？')
  refreshing.value = true
  try {
    const res = await apiManageApi.refresh()
    feedback.message.success(res.msg || 'API 列表刷新成功')
    await tableRef.value?.handleSearch()
  } finally {
    refreshing.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
