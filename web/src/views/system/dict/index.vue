<template>
  <PageContainer title="数据字典">
    <template #action>
      <el-button
        v-permission="'system:dict:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        新增字典
      </el-button>
      <el-button
        v-permission="'system:dict:refresh'"
        type="warning"
        plain
        :loading="refreshing"
        @click="handleRefreshCache"
      >
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
        刷新缓存
      </el-button>
      <el-button
        v-permission="'system:dict:export'"
        plain
        :loading="exporting"
        @click="handleExportCsv"
      >
        <AppIcon icon="material-symbols:download" size="sm" class="mr-1.5" />
        导出 CSV
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="dictApi.getTypeList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.keyword"
          clearable
          class="w-56!"
          placeholder="搜索字典名称或编码"
        />
        <DictSelect
          v-model="queryItems.status"
          dict-type="common_status"
          value-type="number"
          class="w-36!"
          placeholder="筛选状态"
        />
      </template>

      <el-table-column label="字典名称" min-width="170" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="inline-flex items-center gap-1.5">
            <span>{{ row.name }}</span>
            <el-tag v-if="row.is_builtin" type="info" size="small">
              内置
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="type" label="字典编码" min-width="170" show-overflow-tooltip>
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.type }}</code>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="common_status" :value="row.status" />
        </template>
      </el-table-column>
      <el-table-column prop="remark" label="备注" min-width="200" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="175" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="230" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            type="primary"
            link
            @click="openDataDrawer(row as DictTypeItem)"
          >
            字典数据
          </el-button>
          <el-button
            v-if="hasPerm('system:dict:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as DictTypeItem)"
          >
            编辑
          </el-button>
          <template v-if="hasPerm('system:dict:delete')">
            <el-tooltip v-if="row.is_builtin" content="内置字典编码不可修改且禁止删除" placement="top">
              <span>
                <el-button type="danger" link disabled>
                  删除
                </el-button>
              </span>
            </el-tooltip>
            <el-popconfirm
              v-else
              title="确定删除该记录吗？"
              @confirm="handleDelete({ id: row.id })"
            >
              <template #reference>
                <el-button type="danger" link>
                  删除
                </el-button>
              </template>
            </el-popconfirm>
          </template>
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
        <el-form-item label="字典名称" prop="name">
          <el-input v-model="modalForm.name" clearable placeholder="请输入字典名称" />
        </el-form-item>
        <el-form-item label="字典编码" prop="type">
          <el-input
            v-model="modalForm.type"
            clearable
            :disabled="modalAction === 'edit' && modalForm.is_builtin"
            placeholder="请输入字典编码，如 common_status"
          />
        </el-form-item>
        <el-form-item label="状态" prop="status">
          <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
        </el-form-item>
        <el-form-item label="备注" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="3"
            placeholder="请输入备注说明"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>

    <DictDataDrawer v-model:visible="drawerVisible" :dict-type="activeDictType" />
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
import {
  dictApi,
  type DictTypeCreatePayload,
  type DictTypeItem,
  type DictTypeQuery,
  type DictTypeUpdatePayload,
} from '@/api/dict'
import { triggerBlobDownload } from '@/api/file'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictRadio from '@/components/dict/DictRadio.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import { useDictStore } from '@/stores/dict'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'
import DictDataDrawer from './components/DictDataDrawer.vue'

defineOptions({ name: 'SystemDict' })

interface DictTypeFormModel {
  id?: number
  name: string
  type: string
  status: number
  is_builtin: boolean
  remark: string
}

const { hasPerm } = usePermission()
const dictStore = useDictStore()

const tableRef = ref<CrudTableExpose<DictTypeItem> | null>(null)
const queryItems = ref<DictTypeQuery>({})
const refreshing = ref(false)
const exporting = ref(false)
const drawerVisible = ref(false)
const activeDictType = ref<DictTypeItem | null>(null)

function buildCreatePayload(form: DictTypeFormModel): DictTypeCreatePayload {
  return {
    name: form.name.trim(),
    type: form.type.trim(),
    status: form.status,
    remark: form.remark.trim() || null,
  }
}

function buildUpdatePayload(form: DictTypeFormModel): DictTypeUpdatePayload {
  return {
    id: form.id!,
    ...buildCreatePayload(form),
  }
}

const {
  modalVisible,
  modalAction,
  modalTitle,
  modalLoading,
  modalForm,
  bindModalFormRef,
  handleAdd,
  handleEdit,
  handleSave,
  handleDelete,
} = useCrud<DictTypeFormModel, DictTypeFormModel, DictTypeFormModel, { id: number }>({
  name: () => '字典类型',
  initForm: () => ({
    name: '',
    type: '',
    status: 0,
    is_builtin: false,
    remark: '',
  }),
  doCreate: (form) => dictApi.createType(buildCreatePayload(form)),
  doUpdate: (form) => dictApi.updateType(buildUpdatePayload(form)),
  doDelete: dictApi.deleteType,
  refresh: async () => {
    await tableRef.value?.handleSearch()
    void dictStore.loadAllDicts(true).catch(() => undefined)
  },
})

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: '请输入字典名称', trigger: 'blur' }],
  type: [{ required: true, message: '请输入字典编码', trigger: 'blur' }],
}))

function handleOpenEdit(row: DictTypeItem): void {
  handleEdit({
    id: row.id,
    name: row.name,
    type: row.type,
    status: row.status,
    is_builtin: row.is_builtin,
    remark: row.remark ?? '',
  })
}

function openDataDrawer(row: DictTypeItem): void {
  activeDictType.value = row
  drawerVisible.value = true
}

async function handleRefreshCache(): Promise<void> {
  await feedback.confirm('确定刷新数据字典全量缓存吗？')
  refreshing.value = true
  try {
    const res = await dictApi.refreshCache()
    await dictStore.loadAllDicts(true)
    feedback.message.success(res.msg || '字典缓存刷新成功')
  } finally {
    refreshing.value = false
  }
}

async function handleExportCsv(): Promise<void> {
  exporting.value = true
  try {
    const blob = await dictApi.exportTypes({
      keyword: queryItems.value.keyword,
      status: queryItems.value.status,
    })
    triggerBlobDownload(blob, 'dict_types.csv')
    feedback.message.success('字典类型导出成功')
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
