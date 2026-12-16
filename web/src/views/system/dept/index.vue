<template>
  <PageContainer :title="t('views.dept.title')">
    <template #action>
      <el-button
        v-permission="'system:dept:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.dept.createDept') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :is-pagination="false"
      default-expand-all
      :get-data="deptApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.name"
          clearable
          class="w-52!"
          :placeholder="t('views.dept.deptNamePlaceholder')"
        />
      </template>

      <el-table-column prop="name" :label="t('views.dept.deptName')" min-width="200" />
      <el-table-column prop="desc" :label="t('views.dept.desc')" min-width="220" show-overflow-tooltip />
      <el-table-column prop="order" :label="t('views.dept.order')" width="90" align="center" />
      <el-table-column :label="t('common.actions')" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:dept:update')"
            type="primary"
            link
            @click="handleEdit(row)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:dept:delete')"
            :title="t('common.deleteConfirm')"
            @confirm="handleDelete({ dept_id: row.id })"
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
      @save="handleSave(loadDeptTree)"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="110px"
      >
        <el-form-item :label="t('views.dept.parentDept')" prop="parent_id">
          <AppTreeSelect
            :model-value="modalForm.parent_id"
            :data="selectableDeptOptions"
            :disabled="isParentDeptDisabled"
            @update:model-value="(val) => (modalForm.parent_id = val ?? 0)"
          />
        </el-form-item>
        <el-form-item :label="t('views.dept.deptName')" prop="name">
          <el-input v-model="modalForm.name" clearable :placeholder="t('views.dept.deptNamePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.dept.desc')" prop="desc">
          <el-input
            v-model="modalForm.desc"
            type="textarea"
            :rows="3"
            :placeholder="t('views.dept.descPlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('views.dept.order')" prop="order">
          <el-input-number
            :model-value="modalForm.order"
            :min="0"
            @change="(val: number | undefined) => (modalForm.order = val ?? 0)"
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
import { deptApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppTreeSelect from '@/components/form/AppTreeSelect.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import { useUserStore } from '@/stores'
import type { CrudTableExpose } from '@/types/crud'
import type {
  DeptCreatePayload,
  DeptItem,
  DeptQuery,
  DeptUpdatePayload,
} from '@/types/system'

defineOptions({ name: '部门管理' })

interface DeptTreeOption {
  id: number
  name: string
  disabled?: boolean
  children?: DeptTreeOption[]
}

interface DeptFormModel {
  id?: number
  name: string
  desc: string
  order: number
  parent_id: number
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const userStore = useUserStore()
const tableRef = ref<CrudTableExpose<DeptItem> | null>(null)
const queryItems = ref<DeptQuery>({})
const deptTree = ref<DeptItem[]>([])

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
  handleDelete: rawHandleDelete,
} = useCrud<DeptFormModel, DeptCreatePayload, DeptUpdatePayload, { dept_id: number }>({
  name: () => t('views.dept.entityName'),
  initForm: () => ({
    name: '',
    desc: '',
    order: 0,
    parent_id: 0,
  }),
  doCreate: deptApi.create,
  doUpdate: deptApi.update,
  doDelete: deptApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

function markSubtreeDisabled(nodes: DeptItem[], targetId: number, parentDisabled = false): DeptTreeOption[] {
  return nodes.map((node) => {
    const isSelfOrDescendant = parentDisabled || node.id === targetId
    return {
      id: node.id,
      name: node.name,
      disabled: isSelfOrDescendant,
      children: node.children ? markSubtreeDisabled(node.children, targetId, isSelfOrDescendant) : undefined,
    }
  })
}

const selectableDeptOptions = computed<DeptTreeOption[]>(() => {
  const editingId = modalAction.value === 'edit' ? modalForm.value.id : undefined
  const mapped =
    typeof editingId === 'number'
      ? markSubtreeDisabled(deptTree.value, editingId)
      : markSubtreeDisabled(deptTree.value, -1)
  return [{ id: 0, name: t('views.dept.topDept'), children: mapped }]
})

const isParentDeptDisabled = computed(
  () => modalAction.value === 'edit' && !userStore.isSuperUser,
)

const formRules = computed<FormRules>(() => ({
  parent_id: [{ required: true, message: t('views.dept.parentDeptRequired'), trigger: 'change' }],
  name: [{ required: true, message: t('views.dept.deptNameRequired'), trigger: 'blur' }],
}))

async function loadDeptTree(): Promise<void> {
  const res = await deptApi.getList()
  deptTree.value = res.data
}

async function handleDelete(params: { dept_id: number }): Promise<void> {
  await rawHandleDelete(params)
  await loadDeptTree()
}

onMounted(() => {
  void tableRef.value?.handleSearch()
  void loadDeptTree()
})
</script>
