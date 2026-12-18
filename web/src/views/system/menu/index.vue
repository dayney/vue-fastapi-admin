<template>
  <PageContainer :title="t('views.menu.title')">
    <template #action>
      <el-button
        v-permission="'system:menu:create'"
        type="primary"
        @click="handleOpenAddRoot"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.menu.createRootMenu') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      :is-pagination="false"
      :get-data="menuApi.getList"
      @data-change="handleTableDataChange"
    >
      <el-table-column prop="id" label="ID" width="68" align="center" />
      <el-table-column :label="t('views.menu.menuName')" min-width="170" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="inline-flex items-center gap-1.5">
            <span>{{ row.name }}</span>
            <el-tag v-if="row.is_builtin" type="info" size="small">
              {{ t('views.menu.builtinTag') }}
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.menu.menuType')" width="90" align="center">
        <template #default="{ row }">
          <el-tag :type="row.menu_type === 'catalog' ? 'primary' : 'success'" size="small">
            {{ row.menu_type === 'catalog' ? t('views.menu.catalog') : t('views.menu.menu') }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.menu.icon')" width="72" align="center">
        <template #default="{ row }">
          <AppIcon v-if="row.icon" :icon="row.icon" size="lg" class="text-fg-secondary" />
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column prop="sort" :label="t('views.menu.sort')" width="70" align="center" />
      <el-table-column prop="path" :label="t('views.menu.path')" min-width="130" show-overflow-tooltip />
      <el-table-column prop="redirect" :label="t('views.menu.redirect')" min-width="120" show-overflow-tooltip />
      <el-table-column prop="component" :label="t('views.menu.component')" min-width="140" show-overflow-tooltip />
      <el-table-column :label="t('views.menu.controls')" min-width="150" align="center">
        <template #default="{ row }">
          <div v-if="row.menu_type === 'menu'" class="flex items-center justify-center gap-1.5">
            <el-tag size="small" type="primary" effect="light">
              {{ t('views.menu.buttonCount', { count: row.button_count ?? 0 }) }}
            </el-tag>
            <el-tag size="small" type="warning" effect="light">
              {{ t('views.menu.tabCount', { count: row.tab_count ?? 0 }) }}
            </el-tag>
          </div>
          <span v-else class="text-fg-muted">-</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.menu.status')" width="78" align="center">
        <template #default="{ row }">
          <el-switch
            :model-value="row.status"
            :active-value="0"
            :inactive-value="1"
            :loading="switchingKey === `${row.id}-status`"
            :disabled="!hasPerm('system:menu:update')"
            @change="handleToggleStatus(row as MenuItem)"
          />
        </template>
      </el-table-column>
      <el-table-column :label="t('views.menu.keepalive')" width="78" align="center">
        <template #default="{ row }">
          <el-switch
            :model-value="row.keepalive"
            :loading="switchingKey === `${row.id}-keepalive`"
            :disabled="!hasPerm('system:menu:update')"
            @change="handleToggleBoolSwitch(row as MenuItem, 'keepalive')"
          />
        </template>
      </el-table-column>
      <el-table-column :label="t('views.menu.hidden')" width="78" align="center">
        <template #default="{ row }">
          <el-switch
            :model-value="row.is_hidden"
            :loading="switchingKey === `${row.id}-is_hidden`"
            :disabled="!hasPerm('system:menu:update')"
            @change="handleToggleBoolSwitch(row as MenuItem, 'is_hidden')"
          />
        </template>
      </el-table-column>
      <el-table-column :label="t('views.menu.createdAt')" min-width="155" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column :label="t('common.actions')" width="240" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="row.menu_type !== 'menu' && hasPerm('system:menu:create')"
            type="primary"
            link
            @click="handleOpenAddChild(row as MenuItem)"
          >
            {{ t('views.menu.addChild') }}
          </el-button>
          <el-button
            v-if="row.menu_type === 'menu'"
            type="warning"
            link
            @click="openControlsDrawer(row as MenuItem)"
          >
            {{ t('views.menu.manageControls') }}
          </el-button>
          <el-button
            v-if="hasPerm('system:menu:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as MenuItem)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="!row.is_builtin && !row.children?.length && hasPerm('system:menu:delete')"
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
      width="620px"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="110px"
      >
        <el-form-item :label="t('views.menu.menuType')" prop="menu_type">
          <el-radio-group
            :model-value="modalForm.menu_type"
            @change="(val) => (modalForm.menu_type = val as MenuType)"
          >
            <el-radio value="catalog">{{ t('views.menu.catalog') }}</el-radio>
            <el-radio value="menu">{{ t('views.menu.menu') }}</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="t('views.menu.parentMenu')" prop="parent_id">
          <AppTreeSelect
            :model-value="modalForm.parent_id"
            :data="parentTreeOptions"
            @update:model-value="(val) => (modalForm.parent_id = val ?? 0)"
          />
        </el-form-item>
        <el-form-item :label="t('views.menu.menuName')" prop="name">
          <el-input v-model="modalForm.name" clearable :placeholder="t('views.menu.menuNamePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.menu.path')" prop="path">
          <el-input v-model="modalForm.path" clearable :placeholder="t('views.menu.pathPlaceholder')" />
        </el-form-item>
        <el-form-item v-if="modalForm.menu_type === 'menu'" :label="t('views.menu.component')" prop="component">
          <el-input v-model="modalForm.component" clearable :placeholder="t('views.menu.componentPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.menu.componentName')" prop="component_name">
          <el-input
            v-model="modalForm.component_name"
            clearable
            :placeholder="t('views.menu.componentNamePlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('views.menu.redirect')" prop="redirect">
          <el-input
            v-model="modalForm.redirect"
            clearable
            :disabled="modalForm.parent_id !== 0"
            :placeholder="t('views.menu.redirectPlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('views.menu.icon')" prop="icon">
          <IconPicker v-model="modalForm.icon" />
        </el-form-item>
        <el-form-item :label="t('views.menu.sort')" prop="sort">
          <el-input-number
            :model-value="modalForm.sort"
            :min="0"
            @change="(val: number | undefined) => (modalForm.sort = val ?? 0)"
          />
        </el-form-item>
        <div class="grid grid-cols-2 gap-4 md:grid-cols-4">
          <el-form-item :label="t('views.menu.status')" prop="status">
            <el-switch
              :model-value="modalForm.status"
              :active-value="0"
              :inactive-value="1"
              @change="(val) => (modalForm.status = Number(val))"
            />
          </el-form-item>
          <el-form-item :label="t('views.menu.keepalive')" prop="keepalive">
            <el-switch
              :model-value="modalForm.keepalive"
              @change="(val) => (modalForm.keepalive = Boolean(val))"
            />
          </el-form-item>
          <el-form-item :label="t('views.menu.hidden')" prop="is_hidden">
            <el-switch
              :model-value="modalForm.is_hidden"
              @change="(val) => (modalForm.is_hidden = Boolean(val))"
            />
          </el-form-item>
          <el-form-item :label="t('views.menu.alwaysShow')" prop="always_show">
            <el-switch
              :model-value="modalForm.always_show"
              @change="(val) => (modalForm.always_show = Boolean(val))"
            />
          </el-form-item>
        </div>
      </el-form>
    </CrudDialog>

    <PageControlsDrawer
      v-model:visible="controlsDrawerVisible"
      :page-menu="activePageMenu"
      @updated="tableRef?.reload()"
    />
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { menuApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppTreeSelect from '@/components/form/AppTreeSelect.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import IconPicker from '@/components/icon/IconPicker.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import type {
  MenuItem,
  MenuType,
} from '@/types/system'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'
import PageControlsDrawer from './components/PageControlsDrawer.vue'

defineOptions({ name: '菜单管理' })

interface MenuFormModel {
  id?: number
  menu_type: MenuType
  parent_id: number
  name: string
  path: string
  component: string
  component_name: string
  redirect: string
  icon: string
  sort: number
  status: number
  keepalive: boolean
  is_hidden: boolean
  always_show: boolean
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<MenuItem> | null>(null)
const menuTree = ref<MenuItem[]>([])
const switchingKey = ref<string | null>(null)

const controlsDrawerVisible = ref(false)
const activePageMenu = ref<MenuItem | null>(null)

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
} = useCrud<MenuFormModel, MenuFormModel, MenuFormModel, { id: number }>({
  name: () => t('views.menu.entityName'),
  initForm: () => ({
    menu_type: 'catalog',
    parent_id: 0,
    name: '',
    path: '',
    component: '',
    component_name: '',
    redirect: '',
    icon: '',
    sort: 1,
    status: 0,
    keepalive: false,
    is_hidden: false,
    always_show: false,
  }),
  doCreate: (form) =>
    menuApi.create({
      menu_type: form.menu_type,
      parent_id: form.parent_id,
      name: form.name.trim(),
      path: form.path.trim(),
      component: form.menu_type === 'menu' ? form.component.trim() : 'Layout',
      component_name: form.component_name.trim() || null,
      redirect: form.redirect ? form.redirect.trim() : null,
      icon: form.icon || null,
      sort: form.sort,
      status: form.status,
      keepalive: form.keepalive,
      is_hidden: form.is_hidden,
      always_show: form.always_show,
    }),
  doUpdate: (form) =>
    menuApi.update({
      id: form.id!,
      menu_type: form.menu_type,
      parent_id: form.parent_id,
      name: form.name.trim(),
      path: form.path.trim(),
      component: form.menu_type === 'menu' ? form.component.trim() : 'Layout',
      component_name: form.component_name.trim() || null,
      redirect: form.redirect ? form.redirect.trim() : null,
      icon: form.icon || null,
      sort: form.sort,
      status: form.status,
      keepalive: form.keepalive,
      is_hidden: form.is_hidden,
      always_show: form.always_show,
    }),
  doDelete: menuApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const parentTreeOptions = computed(() => [
  { id: 0, name: t('views.menu.rootDir'), children: menuTree.value },
])

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t('views.menu.menuNameRequired'), trigger: 'blur' }],
  path: [{ required: true, message: t('views.menu.pathRequired'), trigger: 'blur' }],
  component: [{ required: true, message: t('views.menu.componentRequired'), trigger: 'blur' }],
}))

function handleTableDataChange(rows: MenuItem[]): void {
  menuTree.value = rows
}

function handleOpenAddRoot(): void {
  handleAdd({
    menu_type: 'catalog',
    parent_id: 0,
  })
}

function handleOpenAddChild(row: MenuItem): void {
  handleAdd({
    menu_type: 'menu',
    parent_id: row.id,
  })
}

function handleOpenEdit(row: MenuItem): void {
  handleEdit({
    id: row.id,
    menu_type: row.menu_type,
    parent_id: row.parent_id,
    name: row.name,
    path: row.path,
    component: row.component,
    component_name: row.component_name ?? '',
    redirect: row.redirect ?? '',
    icon: row.icon ?? '',
    sort: row.sort,
    status: row.status,
    keepalive: row.keepalive,
    is_hidden: row.is_hidden,
    always_show: row.always_show ?? false,
  })
}

function openControlsDrawer(row: MenuItem): void {
  activePageMenu.value = row
  controlsDrawerVisible.value = true
}

async function handleToggleStatus(row: MenuItem): Promise<void> {
  switchingKey.value = `${row.id}-status`
  const prevStatus = row.status
  const nextStatus = prevStatus === 0 ? 1 : 0
  try {
    const res = await menuApi.update({
      id: row.id,
      status: nextStatus,
    })
    row.status = nextStatus
    feedback.message.success(res.msg || t('common.updateSuccess'))
  } catch {
    row.status = prevStatus
  } finally {
    switchingKey.value = null
  }
}

async function handleToggleBoolSwitch(
  row: MenuItem,
  field: 'keepalive' | 'is_hidden',
): Promise<void> {
  switchingKey.value = `${row.id}-${field}`
  const nextValue = !row[field]
  try {
    const res = await menuApi.update({
      id: row.id,
      [field]: nextValue,
    })
    row[field] = nextValue
    feedback.message.success(res.msg || t('common.updateSuccess'))
  } finally {
    switchingKey.value = null
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
