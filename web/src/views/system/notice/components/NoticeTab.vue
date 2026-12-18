<template>
  <div class="flex flex-col gap-4">
    <div class="flex justify-end">
      <el-button
        v-permission="'system:notice:create'"
        type="primary"
        @click="handleOpenAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.notice.createNotice') }}
      </el-button>
    </div>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="noticeApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.title"
          clearable
          class="w-52!"
          :placeholder="t('views.notice.noticeTitlePlaceholder')"
        />
        <DictSelect
          v-model="queryItems.type"
          dict-type="system_notice_type"
          value-type="number"
          class="w-36!"
          :placeholder="t('views.notice.noticeTypePlaceholder')"
        />
        <DictSelect
          v-model="queryItems.status"
          dict-type="common_status"
          value-type="number"
          class="w-36!"
          :placeholder="t('views.notice.noticeStatusPlaceholder')"
        />
      </template>

      <el-table-column :label="t('views.notice.noticeTitle')" min-width="220" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="flex items-center gap-1.5">
            <el-tag v-if="row.is_top" type="danger" size="small" effect="light">
              {{ t('views.notice.topTag') }}
            </el-tag>
            <span class="truncate font-medium text-fg">{{ row.title }}</span>
          </div>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.notice.noticeType')" width="100" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_notice_type" :value="row.type" />
        </template>
      </el-table-column>

      <el-table-column :label="t('views.notice.targetScope')" min-width="140" align="center">
        <template #default="{ row }">
          <div class="inline-flex items-center gap-1">
            <el-tag :type="SCOPE_TAG_TYPE[row.target_scope as NoticeTargetScope] ?? 'info'" size="small">
              {{ t(SCOPE_LABEL_MAP[row.target_scope as NoticeTargetScope] ?? 'views.notice.scopeAll') }}
            </el-tag>
            <span
              v-if="row.target_scope !== 'all' && row.target_ids?.length"
              class="text-caption text-fg-secondary"
            >
              ({{ t('views.notice.targetCountSuffix', { count: row.target_ids.length }) }})
            </span>
          </div>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.notice.noticeStatus')" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="common_status" :value="row.status" />
        </template>
      </el-table-column>

      <el-table-column :label="t('views.notice.publishTime')" min-width="165" align="center">
        <template #default="{ row }">
          <span v-if="row.publish_time">{{ formatDateTime(row.publish_time) }}</span>
          <el-tag v-else type="info" size="small">{{ t('views.notice.unpublished') }}</el-tag>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.notice.createdAt')" min-width="165" align="center">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>

      <el-table-column :label="t('common.actions')" width="210" align="center" fixed="right">
        <template #default="{ row }">
          <el-tooltip
            v-if="hasPerm('system:notice:publish')"
            :content="row.status !== 0 ? t('views.notice.publishDisabledTip') : ''"
            :disabled="row.status === 0"
            placement="top"
          >
            <el-button
              type="success"
              link
              :loading="publishingId === row.id"
              :disabled="row.status !== 0"
              @click="handlePublish(row as NoticeItem)"
            >
              {{ t('views.notice.publish') }}
            </el-button>
          </el-tooltip>
          <el-button
            v-if="hasPerm('system:notice:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as NoticeItem)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:notice:delete')"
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
      width="640px"
      @save="handleSave()"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="105px"
      >
        <el-form-item :label="t('views.notice.noticeTitle')" prop="title">
          <el-input
            v-model="modalForm.title"
            clearable
            maxlength="200"
            :placeholder="t('views.notice.noticeTitlePlaceholder')"
          />
        </el-form-item>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.notice.noticeType')" prop="type">
            <DictRadio v-model="modalForm.type" dict-type="system_notice_type" value-type="number" />
          </el-form-item>
          <el-form-item :label="t('views.notice.noticeStatus')" prop="status">
            <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.notice.isTop')" prop="is_top">
          <el-switch
            :model-value="modalForm.is_top"
            @change="(val) => (modalForm.is_top = Boolean(val))"
          />
        </el-form-item>

        <el-form-item :label="t('views.notice.targetScope')" prop="target_scope">
          <el-radio-group :model-value="modalForm.target_scope" @change="handleScopeChange">
            <el-radio
              v-for="opt in TARGET_SCOPE_OPTIONS"
              :key="opt.value"
              :value="opt.value"
            >
              {{ t(opt.labelKey) }}
            </el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item
          v-if="modalForm.target_scope !== 'all'"
          :label="t(targetFieldLabelKey)"
          prop="target_ids"
        >
          <el-select
            v-model="modalForm.target_ids"
            multiple
            filterable
            clearable
            :loading="targetOptionsLoading"
            :placeholder="t(targetFieldPlaceholderKey)"
            class="w-full"
          >
            <el-option
              v-for="option in currentTargetOptions"
              :key="option.id"
              :label="option.label"
              :value="option.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item :label="t('views.notice.content')" prop="content">
          <el-input
            v-model="modalForm.content"
            type="textarea"
            :rows="5"
            :placeholder="t('views.notice.contentPlaceholder')"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { deptApi, roleApi, userApi } from '@/api'
import {
  noticeApi,
  type NoticeItem,
  type NoticeQuery,
  type NoticeTargetScope,
} from '@/api/notice'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictRadio from '@/components/dict/DictRadio.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'
import type { DeptItem } from '@/types/system'
import { feedback } from '@/utils/feedback'
import { formatDateTime } from '@/utils/format'

interface TargetOption {
  id: number
  label: string
}

interface NoticeFormModel {
  id?: number
  title: string
  content: string
  type: number
  status: number
  is_top: boolean
  target_scope: NoticeTargetScope
  target_ids: number[]
}

const TARGET_SCOPE_OPTIONS: ReadonlyArray<{ value: NoticeTargetScope; labelKey: string }> = [
  { value: 'all', labelKey: 'views.notice.scopeAll' },
  { value: 'dept', labelKey: 'views.notice.scopeDept' },
  { value: 'role', labelKey: 'views.notice.scopeRole' },
  { value: 'user', labelKey: 'views.notice.scopeUser' },
]

const SCOPE_LABEL_MAP: Record<NoticeTargetScope, string> = {
  all: 'views.notice.scopeAll',
  dept: 'views.notice.scopeDept',
  role: 'views.notice.scopeRole',
  user: 'views.notice.scopeUser',
}

const SCOPE_TAG_TYPE: Record<NoticeTargetScope, 'info' | 'primary' | 'warning' | 'success'> = {
  all: 'info',
  dept: 'primary',
  role: 'warning',
  user: 'success',
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<NoticeItem> | null>(null)
const queryItems = ref<NoticeQuery>({})
const publishingId = ref<number | null>(null)

const deptOptions = ref<TargetOption[]>([])
const roleOptions = ref<TargetOption[]>([])
const userOptions = ref<TargetOption[]>([])
const targetOptionsLoading = ref(false)

function flattenDeptTree(nodes: DeptItem[], depth = 0): TargetOption[] {
  const result: TargetOption[] = []
  const prefix = depth > 0 ? `${'　'.repeat(depth)}└─ ` : ''
  for (const node of nodes) {
    result.push({ id: node.id, label: `${prefix}${node.name}` })
    if (node.children?.length) {
      result.push(...flattenDeptTree(node.children, depth + 1))
    }
  }
  return result
}

async function ensureScopeOptionsLoaded(scope: NoticeTargetScope): Promise<void> {
  if (scope === 'all') return
  if (scope === 'dept' && deptOptions.value.length > 0) return
  if (scope === 'role' && roleOptions.value.length > 0) return
  if (scope === 'user' && userOptions.value.length > 0) return

  targetOptionsLoading.value = true
  try {
    if (scope === 'dept') {
      const res = await deptApi.getList()
      deptOptions.value = flattenDeptTree(res.data)
    } else if (scope === 'role') {
      const res = await roleApi.getList({ page: 1, page_size: 100 })
      roleOptions.value = res.data.map((role) => ({ id: role.id, label: role.name }))
    } else if (scope === 'user') {
      const res = await userApi.getList({ page: 1, page_size: 100 })
      userOptions.value = res.data.map((user) => ({
        id: user.id,
        label: user.nickname ? `${user.nickname} (${user.username})` : user.username,
      }))
    }
  } finally {
    targetOptionsLoading.value = false
  }
}

const {
  modalVisible,
  modalTitle,
  modalLoading,
  modalForm,
  modalFormRef,
  bindModalFormRef,
  handleAdd,
  handleEdit,
  handleSave,
  handleDelete,
} = useCrud<NoticeFormModel, NoticeFormModel, NoticeFormModel, { id: number }>({
  name: () => t('views.notice.entityNotice'),
  initForm: () => ({
    title: '',
    content: '',
    type: 1,
    status: 0,
    is_top: false,
    target_scope: 'all',
    target_ids: [],
  }),
  doCreate: (form) =>
    noticeApi.create({
      title: form.title.trim(),
      content: form.content,
      type: form.type,
      status: form.status,
      is_top: form.is_top,
      target_scope: form.target_scope,
      target_ids: form.target_scope === 'all' ? null : form.target_ids,
    }),
  doUpdate: (form) =>
    noticeApi.update({
      id: form.id!,
      title: form.title.trim(),
      content: form.content,
      type: form.type,
      status: form.status,
      is_top: form.is_top,
      target_scope: form.target_scope,
      target_ids: form.target_scope === 'all' ? null : form.target_ids,
    }),
  doDelete: noticeApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const currentTargetOptions = computed<TargetOption[]>(() => {
  if (modalForm.value.target_scope === 'dept') return deptOptions.value
  if (modalForm.value.target_scope === 'role') return roleOptions.value
  if (modalForm.value.target_scope === 'user') return userOptions.value
  return []
})

const targetFieldLabelKey = computed(() => {
  if (modalForm.value.target_scope === 'dept') return 'views.notice.targetDepts'
  if (modalForm.value.target_scope === 'role') return 'views.notice.targetRoles'
  return 'views.notice.targetUsers'
})

const targetFieldPlaceholderKey = computed(() => {
  if (modalForm.value.target_scope === 'dept') return 'views.notice.targetDeptsPlaceholder'
  if (modalForm.value.target_scope === 'role') return 'views.notice.targetRolesPlaceholder'
  return 'views.notice.targetUsersPlaceholder'
})

const targetFieldRequiredKey = computed(() => {
  if (modalForm.value.target_scope === 'dept') return 'views.notice.targetDeptsRequired'
  if (modalForm.value.target_scope === 'role') return 'views.notice.targetRolesRequired'
  return 'views.notice.targetUsersRequired'
})

const formRules = computed<FormRules>(() => ({
  title: [{ required: true, message: t('views.notice.noticeTitleRequired'), trigger: 'blur' }],
  target_ids: [
    {
      validator: (_rule, value: number[] | undefined, callback) => {
        if (modalForm.value.target_scope !== 'all' && (!value || value.length === 0)) {
          callback(new Error(t(targetFieldRequiredKey.value)))
          return
        }
        callback()
      },
      trigger: 'change',
    },
  ],
}))

function handleScopeChange(val: string | number | boolean | undefined): void {
  const scope = val as NoticeTargetScope
  modalForm.value.target_scope = scope
  modalForm.value.target_ids = []
  modalFormRef.value?.clearValidate('target_ids')
  void ensureScopeOptionsLoaded(scope)
}

function handleOpenAdd(): void {
  handleAdd()
}

function handleOpenEdit(row: NoticeItem): void {
  handleEdit({
    id: row.id,
    title: row.title,
    content: row.content,
    type: row.type,
    status: row.status,
    is_top: row.is_top,
    target_scope: row.target_scope,
    target_ids: row.target_ids ? [...row.target_ids] : [],
  })
  void ensureScopeOptionsLoaded(row.target_scope)
}

async function handlePublish(row: NoticeItem): Promise<void> {
  await feedback.confirm(t('views.notice.publishConfirm', { title: row.title }))
  publishingId.value = row.id
  try {
    const res = await noticeApi.publish({ id: row.id })
    feedback.message.success(
      t('views.notice.publishSuccess', { count: res.data.target_count }),
    )
    await tableRef.value?.reload()
  } finally {
    publishingId.value = null
  }
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
