<template>
  <PageContainer title="AI 模型管理">
    <template #action>
      <el-button
        v-permission="'system:ai_model:create'"
        type="primary"
        @click="handleAdd()"
      >
        <AppIcon icon="material-symbols:add" size="sm" class="mr-1.5" />
        新增模型
      </el-button>
    </template>

    <div class="mb-4 flex items-center gap-2 rounded-lg border border-default bg-primary-soft px-3.5 py-2.5 text-caption text-primary">
      <AppIcon icon="carbon:information" size="sm" class="shrink-0" />
      <span>推荐：开发测试可用 Google AI Studio Gemini OpenAI 兼容端点，未来可直接添加本地 Ollama/vLLM 切换。</span>
    </div>

    <CrudTable
      ref="tableRef"
      v-model:query-items="queryItems"
      :get-data="aiModelApi.getList"
    >
      <template #queryBar>
        <el-input
          v-model="queryItems.keyword"
          clearable
          class="w-56!"
          placeholder="搜索编码、名称或模型 ID"
        />
        <el-select
          v-model="queryItems.provider_type"
          clearable
          class="w-48!"
          placeholder="筛选供应商"
        >
          <el-option
            v-for="opt in providerOptions"
            :key="opt.value"
            :label="opt.label"
            :value="opt.value"
          />
        </el-select>
        <el-select
          v-model="queryItems.status"
          clearable
          class="w-36!"
          placeholder="筛选状态"
        >
          <el-option
            v-for="opt in statusOptions"
            :key="opt.value"
            :label="opt.label"
            :value="opt.value"
          />
        </el-select>
      </template>

      <el-table-column label="模型名称" min-width="170" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="flex flex-col gap-0.5">
            <div class="flex items-center gap-1.5">
              <span class="font-medium text-fg">{{ row.name }}</span>
              <el-tag v-if="row.is_default" type="primary" size="small" effect="dark">
                默认
              </el-tag>
            </div>
            <span class="text-caption text-fg-muted">{{ row.code }}</span>
          </div>
        </template>
      </el-table-column>

      <el-table-column label="供应商协议" width="168" align="center">
        <template #default="{ row }">
          <el-tag :type="PROVIDER_TAG_MAP[row.provider_type as AIModelProviderType]" size="small" effect="light">
            {{ resolveProviderLabel(row.provider_type as AIModelProviderType) }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column prop="model_name" label="上游模型 ID" min-width="136" show-overflow-tooltip />

      <el-table-column label="属性标识" min-width="128" align="center">
        <template #default="{ row }">
          <div class="flex flex-wrap items-center justify-center gap-1">
            <el-tag :type="row.is_local ? 'success' : 'info'" size="small" effect="plain">
              {{ row.is_local ? '本地' : '外部' }}
            </el-tag>
            <el-tag v-if="row.admin_only" type="warning" size="small" effect="light">
              仅管理员
            </el-tag>
          </div>
        </template>
      </el-table-column>

      <el-table-column label="计费单价(每百万 Token)" min-width="128" align="right">
        <template #default="{ row }">
          <span class="text-caption text-fg-secondary">
            {{ row.currency }} {{ row.input_price_per_million }} / {{ row.output_price_per_million }}
          </span>
        </template>
      </el-table-column>

      <el-table-column label="API Key" min-width="112" align="center">
        <template #default="{ row }">
          <span v-if="row.has_api_key" class="text-caption text-fg-secondary">
            {{ row.api_key_masked }}
          </span>
          <el-tag v-else type="info" size="small" effect="plain">
            免密/未配置
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="状态" width="76" align="center">
        <template #default="{ row }">
          <el-tag :type="row.status === 0 ? 'success' : 'danger'" size="small" effect="light">
            {{ row.status === 0 ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="操作" width="168" align="center" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="hasPerm('system:ai_model:test')"
            type="success"
            link
            :loading="testingRowId === row.id"
            @click="handleTestRow(row as AIModelItem)"
          >
            测试连通性
          </el-button>
          <el-button
            v-if="hasPerm('system:ai_model:update')"
            type="primary"
            link
            @click="handleOpenEdit(row as AIModelItem)"
          >
            编辑
          </el-button>
          <el-popconfirm
            v-if="hasPerm('system:ai_model:delete')"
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
      width="740px"
    >
      <el-form
        :ref="bindModalFormRef"
        :model="modalForm"
        :rules="formRules"
        label-width="112px"
      >
        <div class="grid gap-x-4 sm:grid-cols-2">
          <el-form-item label="模型名称" prop="name">
            <el-input v-model="modalForm.name" clearable placeholder="请输入展示名称，如 Gemini 2.5 Flash" />
          </el-form-item>
          <el-form-item label="模型编码" prop="code">
            <el-input v-model="modalForm.code" clearable placeholder="请输入唯一编码，如 gemini-2.5-flash" />
          </el-form-item>
        </div>

        <div class="grid gap-x-4 sm:grid-cols-2">
          <el-form-item label="供应商协议" prop="provider_type">
            <el-select v-model="modalForm.provider_type" class="w-full" @change="handleProviderChange">
              <el-option
                v-for="opt in providerOptions"
                :key="opt.value"
                :label="opt.label"
                :value="opt.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="上游模型 ID" prop="model_name">
            <el-input v-model="modalForm.model_name" clearable placeholder="如 gemini-2.5-flash 或 qwen2.5:14b" />
          </el-form-item>
        </div>

        <el-form-item label="接口基地址" prop="base_url">
          <el-input v-model="modalForm.base_url" clearable placeholder="如 https://generativelanguage.googleapis.com/v1beta/openai" />
        </el-form-item>

        <el-form-item label="API Key" prop="api_key">
          <el-input
            v-model="modalForm.api_key"
            type="password"
            show-password
            clearable
            autocomplete="new-password"
            :placeholder="modalAction === 'edit' ? '留空则保持原密钥不变' : '外部模型必填，本地免密模型可留空'"
          />
        </el-form-item>

        <div class="grid gap-x-4 sm:grid-cols-2">
          <el-form-item label="计价币种" prop="currency">
            <el-select v-model="modalForm.currency" class="w-full">
              <el-option v-for="cur in CURRENCY_OPTIONS" :key="cur" :label="cur" :value="cur" />
            </el-select>
          </el-form-item>
          <el-form-item label="排序" prop="sort">
            <el-input-number
              :model-value="modalForm.sort"
              :step="1"
              controls-position="right"
              class="w-full!"
              @update:model-value="(val) => (modalForm.sort = val ?? 0)"
            />
          </el-form-item>
        </div>

        <div class="grid gap-x-4 sm:grid-cols-2">
          <el-form-item label="输入单价" prop="input_price_per_million">
            <el-input-number
              :model-value="modalForm.input_price_per_million"
              :min="0"
              :precision="4"
              :step="0.1"
              controls-position="right"
              class="w-full!"
              @update:model-value="(val) => (modalForm.input_price_per_million = val ?? 0)"
            />
          </el-form-item>
          <el-form-item label="输出单价" prop="output_price_per_million">
            <el-input-number
              :model-value="modalForm.output_price_per_million"
              :min="0"
              :precision="4"
              :step="0.1"
              controls-position="right"
              class="w-full!"
              @update:model-value="(val) => (modalForm.output_price_per_million = val ?? 0)"
            />
          </el-form-item>
        </div>

        <div class="grid gap-x-4 sm:grid-cols-2">
          <el-form-item label="采样温度" prop="temperature">
            <el-input-number
              :model-value="modalForm.temperature"
              :min="0"
              :max="2"
              :precision="2"
              :step="0.1"
              controls-position="right"
              class="w-full!"
              @update:model-value="(val) => (modalForm.temperature = val ?? 0.2)"
            />
          </el-form-item>
          <el-form-item label="最大输出 Token" prop="max_tokens">
            <el-input-number
              :model-value="modalForm.max_tokens"
              :min="1"
              :max="1048576"
              :step="512"
              controls-position="right"
              class="w-full!"
              @update:model-value="(val) => (modalForm.max_tokens = val ?? 4096)"
            />
          </el-form-item>
        </div>

        <div class="grid gap-x-4 sm:grid-cols-2">
          <el-form-item label="超时(秒)" prop="timeout_seconds">
            <el-input-number
              :model-value="modalForm.timeout_seconds"
              :min="5"
              :max="600"
              :step="10"
              controls-position="right"
              class="w-full!"
              @update:model-value="(val) => (modalForm.timeout_seconds = val ?? 120)"
            />
          </el-form-item>
          <el-form-item label="状态" prop="status">
            <el-radio-group
              :model-value="modalForm.status"
              class="flex-nowrap whitespace-nowrap"
              @update:model-value="(val) => (modalForm.status = Number(val))"
            >
              <el-radio
                v-for="opt in statusOptions"
                :key="opt.value"
                :value="opt.value"
              >
                {{ opt.label }}
              </el-radio>
            </el-radio-group>
          </el-form-item>
        </div>

        <div class="grid gap-x-4 sm:grid-cols-3">
          <el-form-item label="本地部署" prop="is_local">
            <el-tooltip content="本地模型强制跳过系统代理直连" placement="top">
              <el-switch
                :model-value="modalForm.is_local"
                @update:model-value="(val) => (modalForm.is_local = Boolean(val))"
              />
            </el-tooltip>
          </el-form-item>
          <el-form-item label="走代理访问" prop="use_proxy">
            <el-tooltip content="启用后端配置的 AI_PROXY_URL 访问外部 API" placement="top">
              <el-switch
                :model-value="modalForm.use_proxy"
                :disabled="Boolean(modalForm.is_local)"
                @update:model-value="(val) => (modalForm.use_proxy = Boolean(val))"
              />
            </el-tooltip>
          </el-form-item>
          <el-form-item label="仅管理员可见" prop="admin_only">
            <el-tooltip content="开启后普通用户的助手下拉框不可见此高阶模型" placement="top">
              <el-switch
                :model-value="modalForm.admin_only"
                @update:model-value="(val) => (modalForm.admin_only = Boolean(val))"
              />
            </el-tooltip>
          </el-form-item>
        </div>

        <div class="grid gap-x-4 sm:grid-cols-3">
          <el-form-item label="支持工具调用" prop="supports_tools">
            <el-switch
              :model-value="modalForm.supports_tools"
              @update:model-value="(val) => (modalForm.supports_tools = Boolean(val))"
            />
          </el-form-item>
          <el-form-item label="设为默认" prop="is_default">
            <el-switch
              :model-value="modalForm.is_default"
              @update:model-value="(val) => (modalForm.is_default = Boolean(val))"
            />
          </el-form-item>
        </div>

        <el-form-item label="备注" prop="remark">
          <el-input
            v-model="modalForm.remark"
            type="textarea"
            :rows="2"
            maxlength="500"
            show-word-limit
            placeholder="请输入模型用途或部署说明"
          />
        </el-form-item>

        <el-alert
          v-if="dialogTestResult"
          :type="dialogTestResult.ok ? 'success' : 'error'"
          show-icon
          closable
          class="mt-2"
          :title="
            dialogTestResult.ok
              ? `连通成功（耗时 ${dialogTestResult.latency_ms}ms）`
              : `连通失败：${`${dialogTestResult.latency_ms}ms`}`
          "
          @close="dialogTestResult = null"
        >
          <p
            v-if="dialogTestResult.ok && dialogTestResult.model_reply"
            class="text-caption mt-1 break-all whitespace-pre-wrap"
          >
            {{ `模型回复：${dialogTestResult.model_reply}` }}
          </p>
          <p
            v-else-if="!dialogTestResult.ok && dialogTestResult.error_detail"
            class="text-caption mt-1 max-h-28 overflow-auto break-all whitespace-pre-wrap"
          >
            {{ dialogTestResult.error_detail }}
          </p>
        </el-alert>
      </el-form>

      <template #footer>
        <div class="flex w-full items-center justify-between gap-2">
          <el-button
            v-if="hasPerm('system:ai_model:test')"
            type="success"
            plain
            :loading="testingDialog"
            @click="handleTestDialog"
          >
            <AppIcon icon="carbon:connection-signal" size="sm" class="mr-1.5" />
            测试连通性
          </el-button>
          <span v-else />
          <div class="flex gap-2">
            <el-button @click="modalVisible = false">
              取消
            </el-button>
            <el-button type="primary" :loading="modalLoading" @click="handleSave()">
              保存
            </el-button>
          </div>
        </div>
      </template>
    </CrudDialog>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import type { FormRules, TagProps } from 'element-plus'
import { aiModelApi } from '@/api'
import CrudDialog from '@/components/crud/CrudDialog.vue'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useCrud } from '@/composables/useCrud'
import { usePermission } from '@/composables/usePermission'
import type {
  AIModelCreatePayload,
  AIModelCurrency,
  AIModelItem,
  AIModelProviderType,
  AIModelQuery,
  AIModelTestResult,
  AIModelUpdatePayload,
} from '@/types/agent'
import type { CrudTableExpose } from '@/types/crud'
import { feedback } from '@/utils/feedback'

defineOptions({ name: 'SystemAiModel' })

interface AIModelFormModel {
  id?: number
  code: string
  name: string
  provider_type: AIModelProviderType
  base_url: string
  model_name: string
  api_key?: string
  is_local: boolean
  use_proxy: boolean
  admin_only: boolean
  supports_tools: boolean
  temperature: number
  max_tokens: number
  input_price_per_million: number
  output_price_per_million: number
  currency: AIModelCurrency
  timeout_seconds: number
  is_default: boolean
  status: number
  sort: number
  remark: string
}

const CURRENCY_OPTIONS: readonly AIModelCurrency[] = ['USD', 'CNY']

const PROVIDER_TAG_MAP: Record<AIModelProviderType, TagProps['type']> = {
  gemini_openai: 'primary',
  openai_compatible: 'info',
  ollama: 'success',
  vllm: 'warning',
}

const PROVIDER_PRESET_BASE_URL: Partial<Record<AIModelProviderType, string>> = {
  gemini_openai: 'https://generativelanguage.googleapis.com/v1beta/openai',
  ollama: 'http://127.0.0.1:11434/v1',
}

const PRESET_BASE_URL_SET = new Set(Object.values(PROVIDER_PRESET_BASE_URL))

const { hasPerm } = usePermission()
const tableRef = ref<CrudTableExpose<AIModelItem> | null>(null)
const queryItems = ref<AIModelQuery>({})
const testingRowId = ref<number | null>(null)
const testingDialog = ref(false)
const dialogTestResult = ref<AIModelTestResult | null>(null)

const providerOptions = computed<Array<{ value: AIModelProviderType; label: string }>>(() => [
  { value: 'gemini_openai', label: 'Gemini (OpenAI 兼容)' },
  { value: 'openai_compatible', label: 'OpenAI 兼容通用' },
  { value: 'ollama', label: 'Ollama 本地' },
  { value: 'vllm', label: 'vLLM 内网' },
])

const statusOptions = computed<Array<{ value: number; label: string }>>(() => [
  { value: 0, label: '启用' },
  { value: 1, label: '停用' },
])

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
} = useCrud<AIModelFormModel, AIModelCreatePayload, AIModelUpdatePayload, { id: number }>({
  name: () => 'AI 模型',
  initForm: () => ({
    code: '',
    name: '',
    provider_type: 'gemini_openai',
    base_url: 'https://generativelanguage.googleapis.com/v1beta/openai',
    model_name: '',
    api_key: '',
    is_local: false,
    use_proxy: false,
    admin_only: false,
    supports_tools: true,
    temperature: 0.2,
    max_tokens: 4096,
    input_price_per_million: 0,
    output_price_per_million: 0,
    currency: 'USD',
    timeout_seconds: 120,
    is_default: false,
    status: 0,
    sort: 0,
    remark: '',
  }),
  doCreate: aiModelApi.create,
  doUpdate: aiModelApi.update,
  doDelete: aiModelApi.delete,
  refresh: () => tableRef.value?.handleSearch(),
})

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: '请输入模型名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入模型编码', trigger: 'blur' }],
  model_name: [{ required: true, message: '请输入上游模型 ID', trigger: 'blur' }],
  base_url: [
    { required: true, message: '请输入接口基地址', trigger: 'blur' },
    {
      pattern: /^https?:\/\/.+/,
      message: '接口基地址必须以 http:// 或 https:// 开头',
      trigger: 'blur',
    },
  ],
  api_key: [
    {
      validator: (_rule, value: string, callback) => {
        const isCreatingRemote = modalAction.value === 'add' && !modalForm.value.is_local
        if (isCreatingRemote && !value.trim()) {
          callback(new Error('非本地模型必须填写 API Key'))
          return
        }
        callback()
      },
      trigger: 'blur',
    },
  ],
}))

function resolveProviderLabel(type: AIModelProviderType): string {
  const matched = providerOptions.value.find((item) => item.value === type)
  return matched ? matched.label : type
}

function handleOpenEdit(row: AIModelItem): void {
  handleEdit({
    id: row.id,
    code: row.code,
    name: row.name,
    provider_type: row.provider_type,
    base_url: row.base_url,
    model_name: row.model_name,
    api_key: '',
    is_local: row.is_local,
    use_proxy: row.use_proxy,
    admin_only: row.admin_only,
    supports_tools: row.supports_tools,
    temperature: row.temperature,
    max_tokens: row.max_tokens,
    input_price_per_million: row.input_price_per_million,
    output_price_per_million: row.output_price_per_million,
    currency: row.currency,
    timeout_seconds: row.timeout_seconds,
    is_default: row.is_default,
    status: row.status,
    sort: row.sort,
    remark: row.remark,
  })
}

function handleProviderChange(provider: AIModelProviderType): void {
  const preset = PROVIDER_PRESET_BASE_URL[provider]
  const currentUrl = modalForm.value.base_url.trim()
  if (preset && (!currentUrl || PRESET_BASE_URL_SET.has(currentUrl))) {
    modalForm.value.base_url = preset
  }
  const shouldLocal = provider === 'ollama' || provider === 'vllm'
  modalForm.value.is_local = shouldLocal
  if (shouldLocal) {
    modalForm.value.use_proxy = false
  }
}

function showTestResult(result: AIModelTestResult): void {
  if (result.ok) {
    const replySuffix = result.model_reply
      ? ` · ${`模型回复：${result.model_reply}`}`
      : ''
    feedback.message.success(
      `${`连通成功（耗时 ${result.latency_ms}ms）`}${replySuffix}`,
    )
    return
  }
  feedback.message.error(`连通失败：${result.error_detail}`, {
    duration: 6000,
    showClose: true,
  })
}

watch(modalVisible, (visible) => {
  if (!visible) {
    dialogTestResult.value = null
  }
})

async function handleTestRow(row: AIModelItem): Promise<void> {
  testingRowId.value = row.id
  try {
    const res = await aiModelApi.test({ id: row.id })
    showTestResult(res.data)
  } finally {
    testingRowId.value = null
  }
}

async function handleTestDialog(): Promise<void> {
  testingDialog.value = true
  dialogTestResult.value = null
  try {
    const res = await aiModelApi.test({
      id: modalForm.value.id,
      base_url: modalForm.value.base_url,
      model_name: modalForm.value.model_name,
      api_key: modalForm.value.api_key || undefined,
      is_local: modalForm.value.is_local,
      use_proxy: modalForm.value.use_proxy,
      timeout_seconds: Math.min(modalForm.value.timeout_seconds, 120),
    })
    dialogTestResult.value = res.data
    showTestResult(res.data)
  } catch (error) {
    const detail = error instanceof Error
      ? error.message
      : typeof error === 'object' && error !== null && 'message' in error
        ? String((error as { message: unknown }).message)
        : String(error)
    dialogTestResult.value = {
      ok: false,
      latency_ms: 0,
      model_reply: '',
      error_detail: detail,
    }
  } finally {
    testingDialog.value = false
  }
}

onMounted(() => {
  tableRef.value?.handleSearch()
})
</script>
