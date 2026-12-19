<template>
  <el-drawer
    v-model="visible"
    :title="`字典数据 — ${dictType?.name ?? ''} (${dictType?.type ?? ''})`"
    size="920px"
    destroy-on-close
  >
    <div class="flex flex-col gap-4">
      <div class="flex items-center justify-end">
        <el-button
          v-permission="'system:dict:create'"
          type="primary"
          @click="handleOpenAdd"
        >
          <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
          新增字典项
        </el-button>
      </div>

      <CrudTable
        ref="tableRef"
        v-model:query-items="queryItems"
        :get-data="dictApi.getDataList"
        :extra-params="extraParams"
      >
        <template #queryBar>
          <el-input
            v-model="queryItems.label"
            clearable
            class="w-48!"
            placeholder="搜索字典标签"
          />
          <DictSelect
            v-model="queryItems.status"
            dict-type="common_status"
            value-type="number"
            class="w-36!"
            placeholder="筛选状态"
          />
        </template>

        <el-table-column label="字典标签" min-width="140">
          <template #default="{ row }">
            <el-tag
              :type="resolveTagType(row.color_type)"
              :class="row.css_class || undefined"
              size="small"
            >
              {{ row.label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="value" label="字典键值" min-width="110" show-overflow-tooltip>
          <template #default="{ row }">
            <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.value }}</code>
          </template>
        </el-table-column>
        <el-table-column label="英文标签" min-width="130" show-overflow-tooltip>
          <template #default="{ row }">
            {{ row.label_i18n?.['en-US'] || '-' }}
          </template>
        </el-table-column>
        <el-table-column prop="sort" label="排序" width="75" align="center" />
        <el-table-column label="默认选中" width="85" align="center">
          <template #default="{ row }">
            <el-tag :type="row.is_default ? 'success' : 'info'" size="small">
              {{ row.is_default ? '默认' : '否' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="85" align="center">
          <template #default="{ row }">
            <DictTag dict-type="common_status" :value="row.status" />
          </template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="120" show-overflow-tooltip>
          <template #default="{ row }">
            {{ row.remark || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="130" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="hasPerm('system:dict:update')"
              type="primary"
              link
              @click="handleOpenEdit(row as DictDataItem)"
            >
              编辑
            </el-button>
            <el-popconfirm
              v-if="hasPerm('system:dict:delete')"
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
        </el-table-column>
      </CrudTable>
    </div>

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
        label-width="120px"
      >
        <el-form-item label="字典标签" prop="label">
          <el-input v-model="modalForm.label" clearable placeholder="请输入字典标签" />
        </el-form-item>
        <el-form-item label="字典键值" prop="value">
          <el-input v-model="modalForm.value" clearable placeholder="请输入字典键值" />
        </el-form-item>
        <el-form-item label="英文标签" prop="enUsLabel">
          <el-input v-model="modalForm.enUsLabel" clearable placeholder="可选，用于英文环境展示" />
        </el-form-item>
        <el-form-item label="标签样式" prop="color_type">
          <div class="flex w-full items-center gap-3">
            <el-select
              v-model="modalForm.color_type"
              clearable
              class="flex-1"
              placeholder="请选择标签样式"
            >
              <el-option
                v-for="option in COLOR_TYPE_OPTIONS"
                :key="option.value"
                :label="option.labelKey"
                :value="option.value"
              >
                <div class="flex items-center justify-between gap-2">
                  <span>{{ option.labelKey }}</span>
                  <el-tag :type="option.value" size="small">
                    {{ modalForm.label || '标签预览' }}
                  </el-tag>
                </div>
              </el-option>
            </el-select>
            <el-tag
              :type="resolveTagType(modalForm.color_type)"
              :class="modalForm.css_class || undefined"
              size="default"
            >
              {{ modalForm.label || '标签预览' }}
            </el-tag>
          </div>
        </el-form-item>
        <el-form-item label="样式类名" prop="css_class">
          <el-input v-model="modalForm.css_class" clearable placeholder="可选自定义 Tailwind/CSS 类名" />
        </el-form-item>
        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item label="排序" prop="sort">
            <el-input-number
              :model-value="modalForm.sort"
              :min="0"
              @change="(val: number | undefined) => (modalForm.sort = val ?? 0)"
            />
          </el-form-item>
          <el-form-item label="默认选中" prop="is_default">
            <el-switch
              :model-value="modalForm.is_default"
              @change="(val) => (modalForm.is_default = Boolean(val))"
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
  </el-drawer>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { FormRules } from 'element-plus'
import {
  dictApi,
  type DictDataCreatePayload,
  type DictDataItem,
  type DictDataQuery,
  type DictDataUpdatePayload,
  type DictTypeItem,
} from '@/api/dict'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictRadio from '@/components/dict/DictRadio.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import { useDictStore } from '@/stores/dict'
import type { DictColorType } from '@/types/common'
import type { CrudTableExpose } from '@/types/crud'

const COLOR_TYPE_OPTIONS: ReadonlyArray<{ value: DictColorType; labelKey: string }> = [
  { value: 'primary', labelKey: '主要 (Primary)' },
  { value: 'success', labelKey: '成功 (Success)' },
  { value: 'info', labelKey: '信息 (Info)' },
  { value: 'warning', labelKey: '警告 (Warning)' },
  { value: 'danger', labelKey: '危险 (Danger)' },
]

const VALID_COLOR_TYPES = new Set<DictColorType>(['primary', 'success', 'info', 'warning', 'danger'])

interface DictDataFormModel {
  id?: number
  dict_type: string
  label: string
  value: string
  sort: number
  status: number
  color_type: DictColorType | ''
  css_class: string
  enUsLabel: string
  is_default: boolean
  remark: string
}

const props = defineProps<{
  dictType: DictTypeItem | null
}>()

const visible = defineModel<boolean>('visible', { default: false })

const { hasPerm } = usePermission()
const dictStore = useDictStore()

const tableRef = ref<CrudTableExpose<DictDataItem> | null>(null)
const queryItems = ref<DictDataQuery>({})
const extraParams = computed(() => ({ dict_type: props.dictType?.type ?? '' }))

function resolveTagType(colorType: string | null | undefined): DictColorType {
  if (colorType && VALID_COLOR_TYPES.has(colorType as DictColorType)) {
    return colorType as DictColorType
  }
  return 'info'
}

function buildCreatePayload(form: DictDataFormModel): DictDataCreatePayload {
  const enUs = form.enUsLabel.trim()
  return {
    dict_type: form.dict_type,
    label: form.label.trim(),
    value: form.value.trim(),
    sort: form.sort,
    status: form.status,
    color_type: form.color_type || null,
    css_class: form.css_class.trim() || null,
    label_i18n: enUs ? { 'en-US': enUs } : null,
    is_default: form.is_default,
    remark: form.remark.trim() || null,
  }
}

function buildUpdatePayload(form: DictDataFormModel): DictDataUpdatePayload {
  return {
    id: form.id!,
    ...buildCreatePayload(form),
  }
}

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
} = useCrud<DictDataFormModel, DictDataFormModel, DictDataFormModel, { id: number }>({
  name: () => '字典项',
  initForm: () => ({
    dict_type: props.dictType?.type ?? '',
    label: '',
    value: '',
    sort: 0,
    status: 0,
    color_type: 'primary',
    css_class: '',
    enUsLabel: '',
    is_default: false,
    remark: '',
  }),
  doCreate: (form) => dictApi.createData(buildCreatePayload(form)),
  doUpdate: (form) => dictApi.updateData(buildUpdatePayload(form)),
  doDelete: dictApi.deleteData,
  refresh: async () => {
    await tableRef.value?.handleSearch()
    void dictStore.loadAllDicts(true).catch(() => undefined)
  },
})

const formRules = computed<FormRules>(() => ({
  label: [{ required: true, message: '请输入字典标签', trigger: 'blur' }],
  value: [{ required: true, message: '请输入字典键值', trigger: 'blur' }],
}))

function handleOpenAdd(): void {
  const currentCount = tableRef.value?.tableData.length ?? 0
  handleAdd({
    dict_type: props.dictType?.type ?? '',
    sort: currentCount + 1,
  })
}

function handleOpenEdit(row: DictDataItem): void {
  handleEdit({
    id: row.id,
    dict_type: row.dict_type,
    label: row.label,
    value: row.value,
    sort: row.sort,
    status: row.status,
    color_type: (row.color_type as DictColorType | null) ?? '',
    css_class: row.css_class ?? '',
    enUsLabel: row.label_i18n?.['en-US'] ?? '',
    is_default: row.is_default,
    remark: row.remark ?? '',
  })
}

watch(
  () => [visible.value, props.dictType?.type] as const,
  async ([isOpen, typeCode]) => {
    if (isOpen && typeCode) {
      queryItems.value = {}
      await nextTick()
      void tableRef.value?.handleSearch()
    }
  },
)
</script>
