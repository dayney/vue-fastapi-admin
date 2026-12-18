<template>
  <PageContainer :title="t('views.post.title')">
    <template #action>
      <el-button
        v-permission="'system:post:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.post.createPost') }}
      </el-button>
      <el-button
        v-permission="'system:post:export'"
        plain
        :loading="exporting"
        @click="handleExport"
      >
        <AppIcon icon="material-symbols:download" size="sm" class="mr-1.5" />
        {{ t('views.post.exportCsv') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="postApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.code"
          clearable
          class="w-44!"
          :placeholder="t('views.post.codePlaceholder')"
        />
        <el-input
          v-model="queryItems.name"
          clearable
          class="w-48!"
          :placeholder="t('views.post.namePlaceholder')"
        />
        <DictSelect
          v-model="queryItems.status"
          dict-type="common_status"
          value-type="number"
          class="w-36!"
          :placeholder="t('views.post.statusPlaceholder')"
        />
      </template>

      <el-table-column prop="code" :label="t('views.post.code')" min-width="130" show-overflow-tooltip />
      <el-table-column prop="name" :label="t('views.post.name')" min-width="160" show-overflow-tooltip />
      <el-table-column prop="sort" :label="t('views.post.sort')" width="90" align="center" />
      <el-table-column :label="t('views.post.status')" width="100" align="center">
        <template #default="{ row }">
          <DictTag dict-type="common_status" :value="row.status" />
        </template>
      </el-table-column>
      <el-table-column prop="remark" :label="t('views.post.remark')" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>
      <el-table-column :label="t('views.post.createdAt')" min-width="170" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column :label="t('common.actions')" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:post:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as PostItem)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:post:delete')"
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
      width="520px"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="100px"
      >
        <el-form-item :label="t('views.post.code')" prop="code">
          <el-input
            v-model="modalForm.code"
            clearable
            maxlength="64"
            :placeholder="t('views.post.codePlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('views.post.name')" prop="name">
          <el-input
            v-model="modalForm.name"
            clearable
            maxlength="50"
            :placeholder="t('views.post.namePlaceholder')"
          />
        </el-form-item>
        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.post.sort')" prop="sort">
            <el-input-number
              :model-value="modalForm.sort"
              :min="0"
              @change="(val: number | undefined) => (modalForm.sort = val ?? 0)"
            />
          </el-form-item>
          <el-form-item :label="t('views.post.status')" prop="status">
            <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
          </el-form-item>
        </div>
        <el-form-item :label="t('views.post.remark')" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="3"
            maxlength="500"
            :placeholder="t('views.post.remarkPlaceholder')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import {
  postApi,
  triggerBlobDownload,
  type PostItem,
  type PostQuery,
} from '@/api/post'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictRadio from '@/components/dict/DictRadio.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: '岗位管理' })

interface PostFormModel {
  id?: number
  code: string
  name: string
  sort: number
  status: number
  remark: string
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<PostItem> | null>(null)
const queryItems = ref<PostQuery>({})
const exporting = ref(false)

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
} = useCrud<PostFormModel, PostFormModel, PostFormModel, { id: number }>({
  name: () => t('views.post.entityName'),
  initForm: () => ({
    code: '',
    name: '',
    sort: 0,
    status: 0,
    remark: '',
  }),
  doCreate: (form) =>
    postApi.create({
      code: form.code.trim(),
      name: form.name.trim(),
      sort: form.sort,
      status: form.status,
      remark: form.remark.trim() || null,
    }),
  doUpdate: (form) =>
    postApi.update({
      id: form.id!,
      code: form.code.trim(),
      name: form.name.trim(),
      sort: form.sort,
      status: form.status,
      remark: form.remark.trim() || null,
    }),
  doDelete: postApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const formRules = computed<FormRules>(() => ({
  code: [{ required: true, message: t('views.post.codeRequired'), trigger: 'blur' }],
  name: [{ required: true, message: t('views.post.nameRequired'), trigger: 'blur' }],
}))

function handleOpenEdit(row: PostItem): void {
  handleEdit({
    id: row.id,
    code: row.code,
    name: row.name,
    sort: row.sort ?? 0,
    status: row.status ?? 0,
    remark: row.remark ?? '',
  })
}

async function handleExport(): Promise<void> {
  exporting.value = true
  try {
    const blob = await postApi.exportCsv({
      code: queryItems.value.code,
      name: queryItems.value.name,
      status: queryItems.value.status,
    })
    triggerBlobDownload(blob, 'posts.csv')
    feedback.message.success(t('views.post.exportSuccess'))
  } catch (err) {
    const message = err instanceof Error ? err.message : t('views.post.exportFailed')
    feedback.message.error(message)
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
