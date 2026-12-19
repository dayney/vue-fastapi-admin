<template>
  <PageContainer :title="t('views.role.title')">
    <template #action>
      <el-button
        v-permission="'system:role:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.role.createRole') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="roleApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.role_name"
          clearable
          class="w-48!"
          :placeholder="t('views.role.roleNamePlaceholder')"
        />
        <el-input
          v-model="queryItems.code"
          clearable
          class="w-44!"
          :placeholder="t('views.role.roleCodePlaceholder')"
        />
        <DictSelect
          v-model="queryItems.status"
          dict-type="common_status"
          value-type="number"
          class="w-32!"
          :placeholder="t('views.role.statusPlaceholder')"
        />
      </template>

      <el-table-column :label="t('views.role.roleName')" min-width="170">
        <template #default="{ row }">
          <div class="flex items-center gap-1.5">
            <el-tag type="primary" effect="light">{{ row.name }}</el-tag>
            <el-tag v-if="row.is_builtin" type="info" size="small">
              {{ t('views.role.builtinTag') }}
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="code" :label="t('views.role.roleCode')" min-width="120" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.code || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="desc" :label="t('views.role.roleDesc')" min-width="160" show-overflow-tooltip />
      <el-table-column :label="t('views.role.dataScope')" min-width="130" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_data_scope" :value="row.data_scope" />
        </template>
      </el-table-column>
      <el-table-column prop="sort" :label="t('views.role.sort')" width="80" align="center" />
      <el-table-column :label="t('views.role.status')" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="common_status" :value="row.status" />
        </template>
      </el-table-column>
      <el-table-column prop="remark" :label="t('views.role.remark')" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>
      <el-table-column :label="t('views.role.createdAt')" min-width="170" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column :label="t('common.actions')" width="220" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:role:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as RoleItem)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-tooltip
            v-if="row.is_builtin && hasPerm('system:role:delete')"
            :content="t('views.role.builtinDeleteTip')"
            placement="top"
          >
            <el-button type="danger" link disabled>
              {{ t('common.delete') }}
            </el-button>
          </el-tooltip>
          <el-popconfirm
            v-else-if="hasPerm('system:role:delete')"
            :title="t('common.deleteConfirm')"
            @confirm="handleDelete({ role_id: row.id })"
          >
            <template #reference>
              <el-button type="danger" link>
                {{ t('common.delete') }}
              </el-button>
            </template>
          </el-popconfirm>
          <el-button
            v-if="hasPerm('system:role:authorize')"
            type="warning"
            link
            @click="router.push(`/system/role/authorize/${row.id}`)"
          >
            {{ t('views.role.authorize') }}
          </el-button>
        </template>
      </el-table-column>
    </CrudTable>

    <CrudDialog
      v-model:visible="modalVisible"
      :title="modalTitle"
      :loading="modalLoading"
      width="580px"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="105px"
      >
        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.role.roleName')" prop="name">
            <el-input v-model="modalForm.name" clearable :placeholder="t('views.role.roleNamePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('views.role.roleCode')" prop="code">
            <el-input
              v-model="modalForm.code"
              clearable
              :disabled="modalAction === 'edit' && modalForm.is_builtin"
              :placeholder="t('views.role.roleCodePlaceholder')"
            />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.role.roleDesc')" prop="desc">
          <el-input
            v-model="modalForm.desc"
            type="textarea"
            :rows="2"
            :placeholder="t('views.role.roleDescPlaceholder')"
          />
        </el-form-item>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.role.dataScope')" prop="data_scope">
            <DictSelect
              v-model="modalForm.data_scope"
              dict-type="system_data_scope"
              value-type="number"
              :clearable="false"
            />
          </el-form-item>
          <el-form-item :label="t('views.role.sort')" prop="sort">
            <el-input-number
              :model-value="modalForm.sort"
              :min="0"
              @change="(val: number | undefined) => (modalForm.sort = val ?? 0)"
            />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.role.status')" prop="status">
          <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
        </el-form-item>

        <el-form-item :label="t('views.role.remark')" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            :placeholder="t('views.role.remarkPlaceholder')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { roleApi } from '@/api/role'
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
import type { RoleItem, RoleQuery } from '@/types/system'
import { onDomainMutated } from '@/utils/eventBus'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: '角色管理' })

interface RoleFormModel {
  id?: number
  name: string
  code: string
  desc: string
  sort: number
  status: number
  data_scope: number
  remark: string
  is_builtin?: boolean
}

const { t } = useI18n()
const router = useRouter()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<RoleItem> | null>(null)
const queryItems = ref<RoleQuery>({})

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
} = useCrud<RoleFormModel, RoleFormModel, RoleFormModel, { role_id: number }>({
  name: () => t('views.role.entityName'),
  initForm: () => ({
    name: '',
    code: '',
    desc: '',
    sort: 0,
    status: 0,
    data_scope: 1,
    remark: '',
    is_builtin: false,
  }),
  doCreate: (form) =>
    roleApi.create({
      name: form.name.trim(),
      code: form.code.trim() || null,
      desc: form.desc,
      sort: form.sort,
      status: form.status,
      data_scope: form.data_scope,
      remark: form.remark.trim() || null,
    }),
  doUpdate: (form) =>
    roleApi.update({
      id: form.id!,
      name: form.name.trim(),
      code: form.code.trim() || null,
      desc: form.desc,
      sort: form.sort,
      status: form.status,
      data_scope: form.data_scope,
      remark: form.remark.trim() || null,
    }),
  doDelete: roleApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

function handleOpenEdit(row: RoleItem): void {
  handleEdit({
    id: row.id,
    name: row.name,
    code: row.code ?? '',
    desc: row.desc ?? '',
    sort: row.sort ?? 0,
    status: row.status ?? 0,
    data_scope: row.data_scope ?? 1,
    remark: row.remark ?? '',
    is_builtin: row.is_builtin,
  })
}

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t('views.role.roleNameRequired'), trigger: 'blur' }],
}))

let unsubscribeRoleMutated: (() => void) | null = null

onMounted(() => {
  unsubscribeRoleMutated = onDomainMutated('role', () => {
    void tableRef.value?.reload()
  })
  void tableRef.value?.handleSearch()
})

onUnmounted(() => {
  unsubscribeRoleMutated?.()
  unsubscribeRoleMutated = null
})
</script>
