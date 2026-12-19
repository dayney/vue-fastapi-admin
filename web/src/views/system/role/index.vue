<template>
  <PageContainer title="角色管理">
    <template #action>
      <el-button
        v-permission="'system:role:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        新建角色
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
          placeholder="请输入角色名称"
        />
        <el-input
          v-model="queryItems.code"
          clearable
          class="w-44!"
          placeholder="请输入角色编码，如 operator"
        />
        <DictSelect
          v-model="queryItems.status"
          dict-type="common_status"
          value-type="number"
          class="w-32!"
          placeholder="筛选状态"
        />
      </template>

      <el-table-column label="角色名称" min-width="170">
        <template #default="{ row }">
          <div class="flex items-center gap-1.5">
            <el-tag type="primary" effect="light">{{ row.name }}</el-tag>
            <el-tag v-if="row.is_builtin" type="info" size="small">
              内置
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="code" label="角色编码" min-width="120" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.code || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="desc" label="角色描述" min-width="160" show-overflow-tooltip />
      <el-table-column label="数据权限" min-width="130" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_data_scope" :value="row.data_scope" />
        </template>
      </el-table-column>
      <el-table-column prop="sort" label="排序" width="80" align="center" />
      <el-table-column label="状态" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="common_status" :value="row.status" />
        </template>
      </el-table-column>
      <el-table-column prop="remark" label="备注" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>
      <el-table-column label="创建时间" min-width="170" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="220" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:role:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as RoleItem)"
          >
            编辑
          </el-button>
          <el-tooltip
            v-if="row.is_builtin && hasPerm('system:role:delete')"
            content="内置角色不可删除"
            placement="top"
          >
            <el-button type="danger" link disabled>
              删除
            </el-button>
          </el-tooltip>
          <el-popconfirm
            v-else-if="hasPerm('system:role:delete')"
            title="确定删除该记录吗？"
            @confirm="handleDelete({ role_id: row.id })"
          >
            <template #reference>
              <el-button type="danger" link>
                删除
              </el-button>
            </template>
          </el-popconfirm>
          <el-button
            v-if="hasPerm('system:role:authorize')"
            type="warning"
            link
            @click="router.push(`/system/role/authorize/${row.id}`)"
          >
            设置权限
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
          <el-form-item label="角色名称" prop="name">
            <el-input v-model="modalForm.name" clearable placeholder="请输入角色名称" />
          </el-form-item>
          <el-form-item label="角色编码" prop="code">
            <el-input
              v-model="modalForm.code"
              clearable
              :disabled="modalAction === 'edit' && modalForm.is_builtin"
              placeholder="请输入角色编码，如 operator"
            />
          </el-form-item>
        </div>

        <el-form-item label="角色描述" prop="desc">
          <el-input
            v-model="modalForm.desc"
            type="textarea"
            :rows="2"
            placeholder="请输入角色描述"
          />
        </el-form-item>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item label="数据权限" prop="data_scope">
            <DictSelect
              v-model="modalForm.data_scope"
              dict-type="system_data_scope"
              value-type="number"
              :clearable="false"
            />
          </el-form-item>
          <el-form-item label="排序" prop="sort">
            <el-input-number
              :model-value="modalForm.sort"
              :min="0"
              @change="(val: number | undefined) => (modalForm.sort = val ?? 0)"
            />
          </el-form-item>
        </div>

        <el-form-item label="状态" prop="status">
          <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
        </el-form-item>

        <el-form-item label="备注" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            placeholder="请输入备注说明"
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
  name: () => '角色',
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
  name: [{ required: true, message: '请输入角色名称', trigger: 'blur' }],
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
