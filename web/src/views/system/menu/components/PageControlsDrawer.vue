<template>
  <el-drawer
    v-model="visible"
    :title="t('views.menuControls.drawerTitle', { name: pageMenu?.name ?? '' })"
    size="760px"
    destroy-on-close
  >
    <div v-loading="loading" class="space-y-6">
      <section
        v-for="section in CONTROL_SECTIONS"
        :key="section.type"
        class="rounded-xl border border-default bg-canvas p-4"
      >
        <div class="mb-3 flex items-center justify-between">
          <div class="flex items-center gap-2">
            <h3 class="text-subtitle font-semibold text-fg">{{ t(section.titleKey) }}</h3>
            <el-tag size="small" type="info">
              {{ getSectionItems(section.type).length }}
            </el-tag>
          </div>
          <el-button
            v-permission="'system:menu:create'"
            type="primary"
            size="small"
            @click="openAddControl(section.type)"
          >
            <AppIcon icon="material-symbols:add" size="xs" class="mr-1" />
            {{ t(section.addBtnKey) }}
          </el-button>
        </div>

        <el-empty
          v-if="getSectionItems(section.type).length === 0"
          :description="t(section.emptyKey)"
          :image-size="56"
        />

        <el-table v-else :data="getSectionItems(section.type)" border size="small" class="w-full">
          <el-table-column :label="t('views.menuControls.controlName')" min-width="130">
            <template #default="{ row }">
              <div class="inline-flex items-center gap-1.5">
                <span>{{ row.name }}</span>
                <el-tag v-if="row.is_builtin" type="info" size="small">
                  {{ t('views.menuControls.builtinTag') }}
                </el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="perms" :label="t('views.menuControls.perms')" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">
              <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.perms }}</code>
            </template>
          </el-table-column>
          <el-table-column prop="sort" :label="t('views.menuControls.sort')" width="70" align="center" />
          <el-table-column :label="t('views.menuControls.status')" width="85" align="center">
            <template #default="{ row }">
              <el-switch
                :model-value="row.status"
                :active-value="0"
                :inactive-value="1"
                :loading="togglingId === row.id"
                :disabled="!hasPerm('system:menu:update')"
                @change="handleToggleStatus(row as MenuItem)"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" width="130" align="center">
            <template #default="{ row }">
              <el-button
                v-if="hasPerm('system:menu:update')"
                type="primary"
                link
                @click="openEditControl(row as MenuItem)"
              >
                {{ t('common.edit') }}
              </el-button>
              <el-popconfirm
                v-if="!row.is_builtin && hasPerm('system:menu:delete')"
                :title="t('common.deleteConfirm')"
                @confirm="handleDeleteControl(row.id)"
              >
                <template #reference>
                  <el-button type="danger" link>
                    {{ t('common.delete') }}
                  </el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </el-table>
      </section>
    </div>

    <CrudDialog
      v-model:visible="formVisible"
      :title="isEditing ? t('views.menuControls.editControl') : t(currentAddTitleKey)"
      :loading="saving"
      width="480px"
      @save="handleSaveControl"
    >
      <el-form
        ref="formRef"
        :model="controlForm"
        :rules="formRules"
        label-width="100px"
      >
        <el-form-item :label="t('views.menuControls.controlName')" prop="name">
          <el-input
            v-model="controlForm.name"
            clearable
            :placeholder="t('views.menuControls.controlNamePlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('views.menuControls.perms')" prop="perms">
          <el-input
            v-model="controlForm.perms"
            clearable
            :placeholder="t('views.menuControls.permsPlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('views.menuControls.sort')" prop="sort">
          <el-input-number
            :model-value="controlForm.sort"
            :min="0"
            @change="(val: number | undefined) => (controlForm.sort = val ?? 0)"
          />
        </el-form-item>
        <el-form-item :label="t('views.menuControls.status')" prop="status">
          <el-switch
            :model-value="controlForm.status"
            :active-value="0"
            :inactive-value="1"
            @change="(val) => (controlForm.status = Number(val))"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </el-drawer>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElLoading, type FormInstance, type FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { menuApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { usePermission } from '@/composables/usePermission'
import type { MenuControlsData, MenuItem } from '@/types/system'
import { feedback } from '@/utils/feedback'

const vLoading = ElLoading.directive

type ControlType = 'button' | 'tab'

const PERMS_RE = /^[a-z][a-z0-9_]*(:[a-z0-9_-]+)+$/

const CONTROL_SECTIONS: ReadonlyArray<{
  type: ControlType
  titleKey: string
  addBtnKey: string
  emptyKey: string
}> = [
  {
    type: 'button',
    titleKey: 'views.menuControls.buttonSection',
    addBtnKey: 'views.menuControls.addButton',
    emptyKey: 'views.menuControls.emptyButtons',
  },
  {
    type: 'tab',
    titleKey: 'views.menuControls.tabSection',
    addBtnKey: 'views.menuControls.addTab',
    emptyKey: 'views.menuControls.emptyTabs',
  },
]

const props = defineProps<{
  pageMenu: MenuItem | null
}>()

const visible = defineModel<boolean>('visible', { default: false })
const emit = defineEmits<{
  updated: []
}>()

const { t } = useI18n()
const { hasPerm } = usePermission()

const loading = ref(false)
const saving = ref(false)
const togglingId = ref<number | null>(null)
const controlsData = ref<MenuControlsData>({ buttons: [], tabs: [] })

const formVisible = ref(false)
const isEditing = ref(false)
const formRef = ref<FormInstance | null>(null)
const controlForm = reactive<{
  id?: number
  menu_type: ControlType
  parent_id: number
  name: string
  perms: string
  sort: number
  status: number
}>({
  menu_type: 'button',
  parent_id: 0,
  name: '',
  perms: '',
  sort: 1,
  status: 0,
})

const currentAddTitleKey = computed(() =>
  controlForm.menu_type === 'tab' ? 'views.menuControls.addTab' : 'views.menuControls.addButton',
)

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t('views.menuControls.controlNameRequired'), trigger: 'blur' }],
  perms: [
    { required: true, message: t('views.menuControls.permsRequired'), trigger: 'blur' },
    {
      trigger: 'blur',
      validator: (_rule, value: string, callback) => {
        if (!PERMS_RE.test(value.trim())) {
          callback(new Error(t('views.menuControls.permsInvalid')))
          return
        }
        callback()
      },
    },
  ],
}))

function getSectionItems(type: ControlType): MenuItem[] {
  return type === 'button' ? controlsData.value.buttons : controlsData.value.tabs
}

async function fetchControls(): Promise<void> {
  if (!props.pageMenu?.id) return
  loading.value = true
  try {
    const res = await menuApi.getControls({ menu_id: props.pageMenu.id })
    controlsData.value = res.data
  } finally {
    loading.value = false
  }
}

watch(
  () => [visible.value, props.pageMenu?.id] as const,
  ([isOpen, menuId]) => {
    if (isOpen && menuId) {
      void fetchControls()
    }
  },
)

function openAddControl(type: ControlType): void {
  if (!props.pageMenu) return
  isEditing.value = false
  const list = getSectionItems(type)
  controlForm.id = undefined
  controlForm.menu_type = type
  controlForm.parent_id = props.pageMenu.id
  controlForm.name = ''
  controlForm.perms = ''
  controlForm.sort = list.length + 1
  controlForm.status = 0
  formVisible.value = true
}

function openEditControl(row: MenuItem): void {
  isEditing.value = true
  controlForm.id = row.id
  controlForm.menu_type = row.menu_type === 'tab' ? 'tab' : 'button'
  controlForm.parent_id = row.parent_id
  controlForm.name = row.name
  controlForm.perms = row.perms ?? ''
  controlForm.sort = row.sort
  controlForm.status = row.status
  formVisible.value = true
}

async function handleSaveControl(): Promise<void> {
  const formEl = formRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    if (isEditing.value && controlForm.id) {
      const res = await menuApi.update({
        id: controlForm.id,
        menu_type: controlForm.menu_type,
        parent_id: controlForm.parent_id,
        name: controlForm.name.trim(),
        perms: controlForm.perms.trim(),
        sort: controlForm.sort,
        status: controlForm.status,
      })
      feedback.message.success(res.msg || t('common.updateSuccess'))
    } else {
      const res = await menuApi.create({
        menu_type: controlForm.menu_type,
        parent_id: controlForm.parent_id,
        name: controlForm.name.trim(),
        perms: controlForm.perms.trim(),
        sort: controlForm.sort,
        status: controlForm.status,
      })
      feedback.message.success(res.msg || t('common.createSuccess'))
    }
    formVisible.value = false
    await fetchControls()
    emit('updated')
  } finally {
    saving.value = false
  }
}

async function handleToggleStatus(row: MenuItem): Promise<void> {
  togglingId.value = row.id
  const prevStatus = row.status
  const nextStatus = prevStatus === 0 ? 1 : 0
  try {
    const res = await menuApi.update({
      id: row.id,
      status: nextStatus,
    })
    row.status = nextStatus
    feedback.message.success(res.msg || t('views.menuControls.toggleSuccess'))
    emit('updated')
  } catch {
    row.status = prevStatus
  } finally {
    togglingId.value = null
  }
}

async function handleDeleteControl(id: number): Promise<void> {
  const res = await menuApi.delete({ id })
  feedback.message.success(res.msg || t('common.deleteSuccess'))
  await fetchControls()
  emit('updated')
}
</script>
