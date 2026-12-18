<template>
  <div class="flex flex-col gap-4">
    <div class="flex justify-end">
      <el-button
        v-permission="'system:notice:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        {{ t('views.notice.createTemplate') }}
      </el-button>
    </div>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="notifyApi.getTemplateList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.code"
          clearable
          class="w-44!"
          :placeholder="t('views.notice.templateCodePlaceholder')"
        />
        <el-input
          v-model="queryItems.name"
          clearable
          class="w-44!"
          :placeholder="t('views.notice.templateNamePlaceholder')"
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

      <el-table-column :label="t('views.notice.templateCode')" min-width="170">
        <template #default="{ row }">
          <div class="flex items-center gap-1.5">
            <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.code }}</code>
            <el-tag v-if="row.is_builtin" type="info" size="small">
              {{ t('views.notice.builtinTag') }}
            </el-tag>
          </div>
        </template>
      </el-table-column>

      <el-table-column prop="name" :label="t('views.notice.templateName')" min-width="150" show-overflow-tooltip />
      <el-table-column prop="nickname" :label="t('views.notice.senderNickname')" min-width="115" show-overflow-tooltip />

      <el-table-column :label="t('views.notice.templateType')" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_notice_type" :value="row.type" />
        </template>
      </el-table-column>

      <el-table-column prop="content" :label="t('views.notice.templateContent')" min-width="230" show-overflow-tooltip />

      <el-table-column :label="t('views.notice.templateParams')" min-width="150">
        <template #default="{ row }">
          <div v-if="row.params?.length" class="flex flex-wrap gap-1">
            <el-tag
              v-for="param in row.params"
              :key="param"
              type="primary"
              size="small"
              effect="plain"
            >
              {{ '{' + param + '}' }}
            </el-tag>
          </div>
          <span v-else class="text-caption text-fg-muted">-</span>
        </template>
      </el-table-column>

      <el-table-column :label="t('views.notice.noticeStatus')" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="common_status" :value="row.status" />
        </template>
      </el-table-column>

      <el-table-column prop="remark" :label="t('views.notice.remark')" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>

      <el-table-column :label="t('common.actions')" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:notice:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as NotifyTemplateItem)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-tooltip
            v-if="hasPerm('system:notice:delete') && row.is_builtin"
            :content="t('views.notice.builtinDeleteTip')"
            placement="top"
          >
            <el-button type="danger" link disabled>
              {{ t('common.delete') }}
            </el-button>
          </el-tooltip>
          <el-popconfirm
            v-else-if="hasPerm('system:notice:delete')"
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
        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.notice.templateCode')" prop="code">
            <el-input
              v-model="modalForm.code"
              clearable
              :disabled="modalAction === 'edit' && modalForm.is_builtin"
              :placeholder="t('views.notice.templateCodePlaceholder')"
            />
            <p v-if="modalAction === 'edit' && modalForm.is_builtin" class="mt-1 text-caption text-fg-muted">
              {{ t('views.notice.builtinCodeTip') }}
            </p>
          </el-form-item>
          <el-form-item :label="t('views.notice.templateName')" prop="name">
            <el-input
              v-model="modalForm.name"
              clearable
              :placeholder="t('views.notice.templateNamePlaceholder')"
            />
          </el-form-item>
        </div>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item :label="t('views.notice.senderNickname')" prop="nickname">
            <el-input
              v-model="modalForm.nickname"
              clearable
              :placeholder="t('views.notice.senderNicknamePlaceholder')"
            />
          </el-form-item>
          <el-form-item :label="t('views.notice.templateType')" prop="type">
            <DictRadio v-model="modalForm.type" dict-type="system_notice_type" value-type="number" />
          </el-form-item>
        </div>

        <el-form-item :label="t('views.notice.noticeStatus')" prop="status">
          <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
        </el-form-item>

        <el-form-item :label="t('views.notice.templateContent')" prop="content">
          <el-input
            v-model="modalForm.content"
            type="textarea"
            :rows="4"
            :placeholder="t('views.notice.templateContentPlaceholder')"
          />
          <div class="mt-2 w-full space-y-1.5 rounded-lg border border-border-subtle bg-subtle p-2.5">
            <p class="text-caption text-fg-secondary">
              {{ t('views.notice.templateParamHint') }}
            </p>
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-caption text-fg-muted">{{ t('views.notice.templateParsedParams') }}:</span>
              <template v-if="parsedPlaceholders.length > 0">
                <el-tag
                  v-for="param in parsedPlaceholders"
                  :key="param"
                  type="primary"
                  size="small"
                  effect="light"
                >
                  {{ '{' + param + '}' }}
                </el-tag>
              </template>
              <span v-else class="text-caption text-fg-muted">
                {{ t('views.notice.templateNoParams') }}
              </span>
            </div>
          </div>
        </el-form-item>

        <el-form-item :label="t('views.notice.remark')" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            :placeholder="t('views.notice.remarkPlaceholder')"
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
import {
  notifyApi,
  type NotifyTemplateItem,
  type NotifyTemplateQuery,
} from '@/api/notify'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import DictRadio from '@/components/dict/DictRadio.vue'
import DictSelect from '@/components/dict/DictSelect.vue'
import DictTag from '@/components/dict/DictTag.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type { CrudTableExpose } from '@/types/crud'

interface TemplateFormModel {
  id?: number
  code: string
  name: string
  nickname: string
  content: string
  type: number
  status: number
  remark: string
  is_builtin: boolean
}

function extractPlaceholders(content: string): string[] {
  const keys: string[] = []
  const seen = new Set<string>()
  const matcher = /\{([^{}]+)\}/g
  for (const match of content.matchAll(matcher)) {
    const rawKey = match[1]?.trim() ?? ''
    if (!rawKey) continue
    const rootKey = rawKey.split('.')[0]?.split('[')[0]?.trim() ?? ''
    if (rootKey && !seen.has(rootKey)) {
      seen.add(rootKey)
      keys.push(rootKey)
    }
  }
  return keys
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<NotifyTemplateItem> | null>(null)
const queryItems = ref<NotifyTemplateQuery>({})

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
} = useCrud<
  TemplateFormModel,
  TemplateFormModel,
  TemplateFormModel,
  { id: number }
>({
  name: () => t('views.notice.entityTemplate'),
  initForm: () => ({
    code: '',
    name: '',
    nickname: '系统通知',
    content: '',
    type: 1,
    status: 0,
    remark: '',
    is_builtin: false,
  }),
  doCreate: (form) =>
    notifyApi.createTemplate({
      code: form.code.trim(),
      name: form.name.trim(),
      nickname: form.nickname.trim(),
      content: form.content,
      type: form.type,
      params: extractPlaceholders(form.content),
      status: form.status,
      remark: form.remark.trim() || null,
    }),
  doUpdate: (form) =>
    notifyApi.updateTemplate({
      id: form.id!,
      ...(form.is_builtin ? {} : { code: form.code.trim() }),
      name: form.name.trim(),
      nickname: form.nickname.trim(),
      content: form.content,
      type: form.type,
      params: extractPlaceholders(form.content),
      status: form.status,
      remark: form.remark.trim() || null,
    }),
  doDelete: notifyApi.deleteTemplate,
  refresh: () => tableRef.value?.handleSearch(),
})

const parsedPlaceholders = computed(() => extractPlaceholders(modalForm.value.content))

const formRules = computed<FormRules>(() => ({
  code: [{ required: true, message: t('views.notice.templateCodeRequired'), trigger: 'blur' }],
  name: [{ required: true, message: t('views.notice.templateNameRequired'), trigger: 'blur' }],
  nickname: [{ required: true, message: t('views.notice.senderNicknameRequired'), trigger: 'blur' }],
  content: [
    { required: true, message: t('views.notice.templateContentRequired'), trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        if (/\{\s*\}/.test(value || '')) {
          callback(new Error(t('views.notice.templateEmptyPlaceholderError')))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
}))

function handleOpenEdit(row: NotifyTemplateItem): void {
  handleEdit({
    id: row.id,
    code: row.code,
    name: row.name,
    nickname: row.nickname,
    content: row.content,
    type: row.type,
    status: row.status,
    remark: row.remark ?? '',
    is_builtin: row.is_builtin,
  })
}

onMounted(() => {
  void tableRef.value?.handleSearch()
})
</script>
