<template>
  <PageContainer :title="t('views.config.title')">
    <template #action>
      <el-button
        v-permission="'system:config:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.config.createConfig') }}
      </el-button>
      <el-button
        v-permission="'system:config:refresh'"
        type="warning"
        plain
        :loading="refreshing"
        @click="handleRefreshCache"
      >
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
        {{ t('views.config.refreshCache') }}
      </el-button>
    </template>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="configApi.getList"
    >
      <template #queryBar>
        <el-select
          v-model="queryItems.category"
          clearable
          filterable
          allow-create
          default-first-option
          class="w-48!"
          :placeholder="t('views.config.categoryPlaceholder')"
        >
          <el-option
            v-for="cat in CATEGORY_OPTIONS"
            :key="cat.value"
            :label="t(cat.labelKey)"
            :value="cat.value"
          />
        </el-select>
        <el-input
          v-model="queryItems.name"
          clearable
          class="w-48!"
          :placeholder="t('views.config.namePlaceholder')"
        />
        <el-input
          v-model="queryItems.config_key"
          clearable
          class="w-52!"
          :placeholder="t('views.config.keyPlaceholder')"
        />
      </template>

      <el-table-column :label="t('views.config.name')" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="inline-flex items-center gap-1.5">
            <span>{{ row.name }}</span>
            <el-tag v-if="row.is_builtin" type="info" size="small">
              {{ t('views.config.builtinTag') }}
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="config_key" :label="t('views.config.configKey')" min-width="210" show-overflow-tooltip>
        <template #default="{ row }">
          <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.config_key }}</code>
        </template>
      </el-table-column>
      <el-table-column prop="category" :label="t('views.config.category')" width="110" align="center">
        <template #default="{ row }">
          <el-tag type="info" size="small" effect="plain">{{ row.category }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.config.value')" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">
          <el-tooltip v-if="!row.visible" :content="t('views.config.visibleTip')" placement="top">
            <span class="inline-flex items-center gap-1 text-fg-muted">
              <AppIcon icon="material-symbols:visibility-off-outline" size="xs" />
              <span class="font-mono text-caption">{{ row.value }}</span>
            </span>
          </el-tooltip>
          <span v-else class="font-mono text-caption text-fg">{{ row.value }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('views.config.valueType')" width="105" align="center">
        <template #default="{ row }">
          <DictTag dict-type="infra_config_type" :value="row.value_type" />
        </template>
      </el-table-column>
      <el-table-column :label="t('views.config.isPublic')" width="90" align="center">
        <template #default="{ row }">
          <el-tag :type="row.is_public ? 'success' : 'info'" size="small">
            {{ row.is_public ? t('views.config.publicTag') : t('views.config.privateTag') }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="remark" :label="t('views.config.remark')" min-width="160" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>
      <el-table-column :label="t('common.actions')" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:config:update')"
            type="primary"
            link
            :loading="editingId === row.id"
            @click="handleOpenEdit(row as ConfigItem)"
          >
            {{ t('common.edit') }}
          </el-button>
          <template v-if="hasPerm('system:config:delete')">
            <el-tooltip v-if="row.is_builtin" :content="t('views.config.builtinKeyTip')" placement="top">
              <span>
                <el-button type="danger" link disabled>
                  {{ t('common.delete') }}
                </el-button>
              </span>
            </el-tooltip>
            <el-popconfirm
              v-else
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
        <el-form-item :label="t('views.config.category')" prop="category">
          <el-select
            v-model="modalForm.category"
            filterable
            allow-create
            default-first-option
            class="w-full"
            :placeholder="t('views.config.categoryPlaceholder')"
          >
            <el-option
              v-for="cat in CATEGORY_OPTIONS"
              :key="cat.value"
              :label="t(cat.labelKey)"
              :value="cat.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('views.config.name')" prop="name">
          <el-input v-model="modalForm.name" clearable :placeholder="t('views.config.namePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('views.config.configKey')" prop="config_key">
          <el-input
            v-model="modalForm.config_key"
            clearable
            :disabled="modalAction === 'edit' && modalForm.is_builtin"
            :placeholder="t('views.config.keyPlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('views.config.valueType')" prop="value_type">
          <el-select
            v-model="modalForm.value_type"
            class="w-full"
            :placeholder="t('views.config.valueTypeRequired')"
            @change="handleValueTypeChange"
          >
            <el-option
              v-for="opt in VALUE_TYPE_OPTIONS"
              :key="opt.value"
              :label="t(opt.labelKey)"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('views.config.value')" prop="value">
          <div v-if="modalForm.value_type === 'boolean'" class="flex items-center gap-3">
            <el-switch
              :model-value="modalForm.value.trim().toLowerCase() === 'true' || modalForm.value.trim() === '1'"
              @change="(val) => (modalForm.value = val ? 'true' : 'false')"
            />
            <span class="font-mono text-caption text-fg-secondary">
              {{ modalForm.value.trim().toLowerCase() === 'true' || modalForm.value.trim() === '1' ? 'true' : 'false' }}
            </span>
          </div>
          <div v-else-if="modalForm.value_type === 'json'" class="flex w-full flex-col gap-2">
            <el-input
              v-model="modalForm.value"
              type="textarea"
              :rows="5"
              :placeholder="t('views.config.valueJsonPlaceholder')"
            />
            <div class="flex justify-end">
              <el-button size="small" plain @click="handleFormatJson">
                <AppIcon icon="material-symbols:code" size="xs" class="mr-1" />
                {{ t('views.config.formatJson') }}
              </el-button>
            </div>
          </div>
          <el-input
            v-else-if="modalForm.value_type === 'number'"
            v-model="modalForm.value"
            clearable
            :placeholder="t('views.config.valueNumberPlaceholder')"
          />
          <el-input
            v-else
            v-model="modalForm.value"
            clearable
            :type="modalForm.visible ? 'text' : 'password'"
            :show-password="!modalForm.visible"
            :placeholder="t('views.config.valuePlaceholder')"
          />
        </el-form-item>
        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.config.isPublic')" prop="is_public">
            <el-switch
              :model-value="modalForm.is_public"
              @change="(val) => (modalForm.is_public = Boolean(val))"
            />
          </el-form-item>
          <el-form-item :label="t('views.config.visible')" prop="visible">
            <el-switch
              :model-value="modalForm.visible"
              @change="(val) => (modalForm.visible = Boolean(val))"
            />
          </el-form-item>
        </div>
        <el-form-item :label="t('views.config.remark')" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            :placeholder="t('views.config.remarkPlaceholder')"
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
  configApi,
  type ConfigCreatePayload,
  type ConfigItem,
  type ConfigQuery,
  type ConfigUpdatePayload,
  type ConfigValueType,
} from '@/api/config'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'
import { safeFormatJson } from '@/utils/format'

defineOptions({ name: 'SystemConfig' })

const CATEGORY_OPTIONS: ReadonlyArray<{ value: string; labelKey: string }> = [
  { value: 'security', labelKey: 'views.config.categorySecurity' },
  { value: 'infra', labelKey: 'views.config.categoryInfra' },
  { value: 'site', labelKey: 'views.config.categorySite' },
  { value: 'sys', labelKey: 'views.config.categorySys' },
]

const VALUE_TYPE_OPTIONS: ReadonlyArray<{ value: ConfigValueType; labelKey: string }> = [
  { value: 'string', labelKey: 'views.config.typeString' },
  { value: 'number', labelKey: 'views.config.typeNumber' },
  { value: 'boolean', labelKey: 'views.config.typeBoolean' },
  { value: 'json', labelKey: 'views.config.typeJson' },
]

interface ConfigFormModel {
  id?: number
  category: string
  name: string
  config_key: string
  value: string
  value_type: ConfigValueType
  is_builtin: boolean
  is_public: boolean
  visible: boolean
  remark: string
}

const { t } = useI18n()
const { hasPerm } = usePermission()

const tableRef = ref<CrudTableExpose<ConfigItem> | null>(null)
const queryItems = ref<ConfigQuery>({})
const refreshing = ref(false)
const editingId = ref<number | null>(null)

function buildCreatePayload(form: ConfigFormModel): ConfigCreatePayload {
  return {
    category: form.category.trim(),
    type: 'custom',
    name: form.name.trim(),
    config_key: form.config_key.trim(),
    value: form.value,
    value_type: form.value_type,
    is_public: form.is_public,
    visible: form.visible,
    remark: form.remark.trim() || null,
  }
}

function buildUpdatePayload(form: ConfigFormModel): ConfigUpdatePayload {
  return {
    id: form.id!,
    category: form.category.trim(),
    name: form.name.trim(),
    config_key: form.is_builtin ? undefined : form.config_key.trim(),
    value: form.value,
    value_type: form.value_type,
    is_public: form.is_public,
    visible: form.visible,
    remark: form.remark.trim() || null,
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
} = useCrud<ConfigFormModel, ConfigFormModel, ConfigFormModel, { id: number }>({
  name: () => t('views.config.entityName'),
  initForm: () => ({
    category: 'sys',
    name: '',
    config_key: '',
    value: '',
    value_type: 'string',
    is_builtin: false,
    is_public: false,
    visible: true,
    remark: '',
  }),
  doCreate: (form) => configApi.create(buildCreatePayload(form)),
  doUpdate: (form) => configApi.update(buildUpdatePayload(form)),
  doDelete: configApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

function validateConfigValue(_rule: unknown, rawVal: string, callback: (err?: Error) => void): void {
  const value = rawVal ?? ''
  const vt = modalForm.value.value_type
  if (vt === 'string') {
    callback()
    return
  }
  if (vt === 'number') {
    const trimmed = value.trim()
    if (!trimmed || !Number.isFinite(Number(trimmed))) {
      callback(new Error(t('views.config.valueNumberInvalid')))
      return
    }
    callback()
    return
  }
  if (vt === 'boolean') {
    const normalized = value.trim().toLowerCase()
    if (!['true', 'false', '1', '0'].includes(normalized)) {
      callback(new Error(t('views.config.valueBooleanInvalid')))
      return
    }
    callback()
    return
  }
  try {
    JSON.parse(value)
    callback()
  } catch {
    callback(new Error(t('views.config.valueJsonInvalid')))
  }
}

const formRules = computed<FormRules>(() => ({
  category: [{ required: true, message: t('views.config.categoryRequired'), trigger: 'change' }],
  name: [{ required: true, message: t('views.config.nameRequired'), trigger: 'blur' }],
  config_key: [{ required: true, message: t('views.config.configKeyRequired'), trigger: 'blur' }],
  value_type: [{ required: true, message: t('views.config.valueTypeRequired'), trigger: 'change' }],
  value: [{ validator: validateConfigValue, trigger: 'blur' }],
}))

function handleValueTypeChange(nextType: ConfigValueType): void {
  if (nextType === 'boolean') {
    const normalized = modalForm.value.value.trim().toLowerCase()
    modalForm.value.value = normalized === 'true' || normalized === '1' ? 'true' : 'false'
    return
  }
  if (nextType === 'number') {
    const trimmed = modalForm.value.value.trim()
    if (!trimmed || !Number.isFinite(Number(trimmed))) {
      modalForm.value.value = '0'
    }
    return
  }
  if (nextType === 'json') {
    try {
      JSON.parse(modalForm.value.value)
    } catch {
      modalForm.value.value = '{}'
    }
  }
}

function handleFormatJson(): void {
  try {
    JSON.parse(modalForm.value.value)
    modalForm.value.value = safeFormatJson(modalForm.value.value)
  } catch {
    feedback.message.error(t('views.config.valueJsonInvalid'))
  }
}

async function handleOpenEdit(row: ConfigItem): Promise<void> {
  let target = row
  if (!row.visible) {
    editingId.value = row.id
    try {
      const res = await configApi.getById({ id: row.id })
      target = res.data
    } finally {
      editingId.value = null
    }
  }
  handleEdit({
    id: target.id,
    category: target.category,
    name: target.name,
    config_key: target.config_key,
    value: target.value,
    value_type: target.value_type,
    is_builtin: target.is_builtin,
    is_public: target.is_public,
    visible: target.visible,
    remark: target.remark ?? '',
  })
}

async function handleRefreshCache(): Promise<void> {
  await feedback.confirm(t('views.config.refreshConfirm'))
  refreshing.value = true
  try {
    const res = await configApi.refreshCache()
    feedback.message.success(res.msg || t('views.config.refreshSuccess'))
  } finally {
    refreshing.value = false
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
