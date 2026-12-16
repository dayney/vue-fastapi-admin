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
          class="w-52!"
          :placeholder="t('views.role.roleNamePlaceholder')"
        />
      </template>

      <el-table-column :label="t('views.role.roleName')" min-width="150">
        <template #default="{ row }">
          <el-tag type="primary" effect="light">{{ row.name }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="desc" :label="t('views.role.roleDesc')" min-width="220" show-overflow-tooltip />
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
            @click="handleEdit(row)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:role:delete')"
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
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="105px"
      >
        <el-form-item :label="t('views.role.roleName')" prop="name">
          <el-input v-model="modalForm.name" clearable :placeholder="t('views.role.roleNamePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.role.roleDesc')" prop="desc">
          <el-input
            v-model="modalForm.desc"
            type="textarea"
            :rows="3"
            :placeholder="t('views.role.roleDescPlaceholder')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { roleApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import type { RoleCreatePayload, RoleItem, RoleQuery, RoleUpdatePayload } from '@/types/system'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: '角色管理' })

interface RoleFormModel {
  id?: number
  name: string
  desc: string
}

const { t } = useI18n()
const router = useRouter()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<RoleItem> | null>(null)
const queryItems = ref<RoleQuery>({})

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
} = useCrud<RoleFormModel, RoleCreatePayload, RoleUpdatePayload, { role_id: number }>({
  name: () => t('views.role.entityName'),
  initForm: () => ({
    name: '',
    desc: '',
  }),
  doCreate: roleApi.create,
  doUpdate: roleApi.update,
  doDelete: roleApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t('views.role.roleNameRequired'), trigger: 'blur' }],
}))

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
