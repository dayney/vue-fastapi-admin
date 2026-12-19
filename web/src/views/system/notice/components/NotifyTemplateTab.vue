<template>
  <div class="flex flex-col gap-4">
    <div class="flex justify-end">
      <el-button
        v-permission="'system:notice:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        新增模板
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
          placeholder="请输入模板编码（如 order_paid）"
        />
        <el-input
          v-model="queryItems.name"
          clearable
          class="w-44!"
          placeholder="请输入模板名称"
        />
        <DictSelect
          v-model="queryItems.type"
          dict-type="system_notice_type"
          value-type="number"
          class="w-36!"
          placeholder="请选择类型"
        />
        <DictSelect
          v-model="queryItems.status"
          dict-type="common_status"
          value-type="number"
          class="w-36!"
          placeholder="请选择状态"
        />
      </template>

      <el-table-column label="模板编码" min-width="170">
        <template #default="{ row }">
          <div class="flex items-center gap-1.5">
            <code class="rounded bg-subtle px-1.5 py-0.5 text-caption text-primary">{{ row.code }}</code>
            <el-tag v-if="row.is_builtin" type="info" size="small">
              内置
            </el-tag>
          </div>
        </template>
      </el-table-column>

      <el-table-column prop="name" label="模板名称" min-width="150" show-overflow-tooltip />
      <el-table-column prop="nickname" label="发送人昵称" min-width="115" show-overflow-tooltip />

      <el-table-column label="消息类型" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="system_notice_type" :value="row.type" />
        </template>
      </el-table-column>

      <el-table-column prop="content" label="模板内容" min-width="230" show-overflow-tooltip />

      <el-table-column label="模板参数" min-width="150">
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

      <el-table-column label="状态" width="95" align="center">
        <template #default="{ row }">
          <DictTag dict-type="common_status" :value="row.status" />
        </template>
      </el-table-column>

      <el-table-column prop="remark" label="备注" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.remark || '-' }}
        </template>
      </el-table-column>

      <el-table-column label="操作" width="150" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:notice:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as NotifyTemplateItem)"
          >
            编辑
          </el-button>
          <el-tooltip
            v-if="hasPerm('system:notice:delete') && row.is_builtin"
            content="内置模板禁止删除"
            placement="top"
          >
            <el-button type="danger" link disabled>
              删除
            </el-button>
          </el-tooltip>
          <el-popconfirm
            v-else-if="hasPerm('system:notice:delete')"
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
          <el-form-item label="模板编码" prop="code">
            <el-input
              v-model="modalForm.code"
              clearable
              :disabled="modalAction === 'edit' && modalForm.is_builtin"
              placeholder="请输入模板编码（如 order_paid）"
            />
            <p v-if="modalAction === 'edit' && modalForm.is_builtin" class="mt-1 text-caption text-fg-muted">
              内置模板编码不允许修改
            </p>
          </el-form-item>
          <el-form-item label="模板名称" prop="name">
            <el-input
              v-model="modalForm.name"
              clearable
              placeholder="请输入模板名称"
            />
          </el-form-item>
        </div>

        <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <el-form-item label="发送人昵称" prop="nickname">
            <el-input
              v-model="modalForm.nickname"
              clearable
              placeholder="请输入发送人昵称"
            />
          </el-form-item>
          <el-form-item label="消息类型" prop="type">
            <DictRadio v-model="modalForm.type" dict-type="system_notice_type" value-type="number" />
          </el-form-item>
        </div>

        <el-form-item label="状态" prop="status">
          <DictRadio v-model="modalForm.status" dict-type="common_status" value-type="number" />
        </el-form-item>

        <el-form-item label="模板内容" prop="content">
          <el-input
            v-model="modalForm.content"
            type="textarea"
            :rows="4"
            placeholder="请输入模板内容，支持 {param} 占位符"
          />
          <div class="mt-2 w-full space-y-1.5 rounded-lg border border-border-subtle bg-subtle p-2.5">
            <p class="text-caption text-fg-secondary">
              支持使用 {param} 形式插入动态参数占位符，例如：{title}、{summary}。
            </p>
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-caption text-fg-muted">已识别占位符:</span>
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
                暂无占位符
              </span>
            </div>
          </div>
        </el-form-item>

        <el-form-item label="备注" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            placeholder="请输入备注"
          />
        </el-form-item>
      </el-form>
    </CrudDialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { FormRules } from 'element-plus'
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
  name: () => '站内信模板',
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
  code: [{ required: true, message: '请输入模板编码', trigger: 'blur' }],
  name: [{ required: true, message: '请输入模板名称', trigger: 'blur' }],
  nickname: [{ required: true, message: '请输入发送人昵称', trigger: 'blur' }],
  content: [
    { required: true, message: '请输入模板内容', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        if (/\{\s*\}/.test(value || '')) {
          callback(new Error('模板内容不允许包含空占位符 {}'))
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
