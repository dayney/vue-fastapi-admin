<template>
  <div
    class="relative shrink-0 px-3 pb-3 pt-2"
    @dragenter.prevent="handleDragEnter"
    @dragover.prevent="isDragging = true"
    @dragleave.prevent="handleDragLeave"
    @drop.prevent="handleDrop"
  >
    <!-- 拖拽上传遮罩 -->
    <div
      v-if="isDragging"
      class="pointer-events-none absolute inset-2 z-20 flex items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-primary bg-primary-soft/90 text-body font-medium text-primary"
    >
      <AppIcon icon="mdi:cloud-upload-outline" size="lg" />
      <span>{{ t('agent.dropOverlayTip') }}</span>
    </div>

    <!-- 顶部轻量标签：当前页面上下文与待上传附件 -->
    <div class="mb-2 flex flex-wrap items-center gap-1.5 px-1">
      <span
        v-if="pageContextLabel"
        class="inline-flex items-center gap-1 rounded-full border border-border-subtle bg-subtle px-2.5 py-0.5 text-caption text-fg-secondary"
      >
        <AppIcon icon="mdi:map-marker-outline" size="xs" class="text-primary" />
        <span>{{ pageContextLabel }}</span>
      </span>

      <span
        v-for="file in pendingAttachments"
        :key="file.file_id"
        class="inline-flex items-center gap-1 rounded-full border border-primary/40 bg-primary-soft px-2.5 py-0.5 text-caption text-primary"
      >
        <AppIcon icon="mdi:file-delimited-outline" size="xs" />
        <span class="max-w-44 truncate">{{ file.filename }}</span>
        <button
          type="button"
          class="ml-0.5 flex h-4 w-4 items-center justify-center rounded-full hover:bg-surface"
          :title="t('agent.removeAttachment')"
          @click="emit('removeAttachment', file.file_id)"
        >
          <AppIcon icon="mdi:close" size="xs" />
        </button>
      </span>
    </div>

    <!-- 胶囊输入框主容器 -->
    <div
      class="rounded-2xl border border-default bg-surface p-2 shadow-card transition-colors focus-within:border-primary"
      @paste="handlePaste"
    >
      <el-input
        v-model="draft"
        type="textarea"
        :autosize="{ minRows: 1, maxRows: 5 }"
        resize="none"
        :placeholder="t('agent.inputPlaceholder')"
        class="agent-composer-input"
        @keydown="handleKeydown"
      />

      <!-- 粘贴花名册文本提示 -->
      <div
        v-if="showPasteHint"
        class="mt-1 flex items-center gap-1 px-2 text-caption text-primary"
      >
        <AppIcon icon="mdi:information-outline" size="xs" />
        <span>{{ t('agent.pasteImportHint') }}</span>
      </div>

      <!-- 底部操作栏：左上传+执行模式，右模型+发送/中止 -->
      <div class="mt-2 flex flex-wrap items-center justify-between gap-2 px-1">
        <div class="flex items-center gap-1.5">
          <el-tooltip :content="t('agent.attachTip')" placement="top">
            <el-upload
              :auto-upload="false"
              :show-file-list="false"
              accept=".csv,.xlsx"
              :on-change="handleFileSelect"
              class="inline-flex"
            >
              <button
                type="button"
                class="flex h-7 w-7 items-center justify-center rounded-full border border-default bg-canvas text-fg-secondary transition-colors hover:border-primary hover:text-primary"
                :disabled="uploading"
              >
                <AppIcon
                  :icon="uploading ? 'mdi:loading' : 'mdi:plus'"
                  size="sm"
                  :class="uploading ? 'animate-spin' : ''"
                />
              </button>
            </el-upload>
          </el-tooltip>

          <!-- 执行模式下拉 -->
          <el-dropdown trigger="click" @command="handleModeCommand">
            <button
              type="button"
              class="inline-flex h-7 items-center gap-1 rounded-full border border-default bg-canvas px-2.5 text-caption text-fg-secondary transition-colors hover:border-primary hover:text-fg"
            >
              <AppIcon :icon="currentModeOption.icon" size="xs" :class="currentModeOption.colorClass" />
              <span>{{ t(currentModeOption.labelKey) }}</span>
              <AppIcon icon="mdi:chevron-down" size="xs" />
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="mode in EXECUTION_MODE_OPTIONS"
                  :key="mode.value"
                  :command="mode.value"
                >
                  <div class="flex items-start gap-2 py-0.5">
                    <AppIcon :icon="mode.icon" size="sm" :class="['mt-0.5 shrink-0', mode.colorClass]" />
                    <div class="min-w-0">
                      <div class="flex items-center gap-1.5 text-body font-medium text-fg">
                        <span>{{ t(mode.labelKey) }}</span>
                        <AppIcon
                          v-if="executionMode === mode.value"
                          icon="mdi:check"
                          size="xs"
                          class="text-primary"
                        />
                      </div>
                      <div class="text-caption text-fg-muted">{{ t(mode.descKey) }}</div>
                    </div>
                  </div>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>

        <div class="flex items-center gap-2">
          <!-- 模型选择器 -->
          <el-select
            :model-value="selectedModelId ?? undefined"
            size="small"
            class="w-36!"
            :placeholder="t('agent.selectModel')"
            :disabled="models.length === 0"
            @update:model-value="handleModelChange"
          >
            <el-option
              v-for="model in models"
              :key="model.id"
              :label="model.name"
              :value="model.id"
            >
              <div class="flex items-center justify-between gap-2">
                <span class="truncate">{{ model.name }}</span>
                <el-tag v-if="model.is_local" type="success" size="small" effect="light">
                  {{ t('agent.localBadge') }}
                </el-tag>
              </div>
            </el-option>
          </el-select>

          <!-- 发送 / 中止按钮 -->
          <el-tooltip
            v-if="isStreaming"
            :content="t('agent.stop')"
            placement="top"
          >
            <el-button
              type="danger"
              circle
              size="small"
              :aria-label="t('agent.stop')"
              @click="emit('stop')"
            >
              <AppIcon icon="mdi:stop" size="xs" />
            </el-button>
          </el-tooltip>
          <el-tooltip
            v-else
            :content="t('agent.send')"
            placement="top"
          >
            <el-button
              type="primary"
              circle
              size="small"
              :aria-label="t('agent.send')"
              :disabled="!canSend"
              @click="handleSend"
            >
              <AppIcon icon="mdi:arrow-up" size="sm" />
            </el-button>
          </el-tooltip>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { UploadFile } from 'element-plus'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/icon/AppIcon.vue'
import type {
  AgentAttachment,
  AgentAvailableModel,
  AgentExecutionMode,
  AgentPageContext,
} from '@/types/agent'

interface ExecutionModeOption {
  value: AgentExecutionMode
  labelKey: string
  descKey: string
  icon: string
  colorClass: string
}

const EXECUTION_MODE_OPTIONS: ReadonlyArray<ExecutionModeOption> = [
  {
    value: 'safe_readonly',
    labelKey: 'agent.modes.safe_readonly',
    descKey: 'agent.modes.safe_readonly_desc',
    icon: 'mdi:eye-outline',
    colorClass: 'text-info',
  },
  {
    value: 'confirm_write',
    labelKey: 'agent.modes.confirm_write',
    descKey: 'agent.modes.confirm_write_desc',
    icon: 'mdi:shield-check-outline',
    colorClass: 'text-primary',
  },
  {
    value: 'auto_write',
    labelKey: 'agent.modes.auto_write',
    descKey: 'agent.modes.auto_write_desc',
    icon: 'mdi:lightning-bolt-outline',
    colorClass: 'text-warning',
  },
]

const props = defineProps<{
  models: AgentAvailableModel[]
  selectedModelId: number | null
  executionMode: AgentExecutionMode
  pageContext: AgentPageContext
  pendingAttachments: AgentAttachment[]
  uploading: boolean
  isStreaming: boolean
}>()

const emit = defineEmits<{
  send: [text: string]
  stop: []
  uploadFile: [file: File]
  removeAttachment: [fileId: string]
  updateModel: [modelId: number]
  updateMode: [mode: AgentExecutionMode]
}>()

const { t } = useI18n()
const draft = ref('')
const isDragging = ref(false)
const pastedMultiline = ref(false)
let dragDepth = 0

const pageContextLabel = computed(() => {
  if (!props.pageContext.page_name) return ''
  return t('agent.contextPrefix', { page: props.pageContext.page_name })
})

const currentModeOption = computed<ExecutionModeOption>(() => {
  return (
    EXECUTION_MODE_OPTIONS.find((item) => item.value === props.executionMode) ??
    EXECUTION_MODE_OPTIONS[1]!
  )
})

const canSend = computed(() => {
  if (props.uploading) return false
  return Boolean(draft.value.trim()) || props.pendingAttachments.length > 0
})

const showPasteHint = computed(() => {
  if (!pastedMultiline.value && !draft.value.includes(',')) return false
  const lines = draft.value.split(/\r?\n/).filter((l) => l.trim())
  return lines.length >= 2 && /[,，\t]/.test(draft.value)
})

function handleSend(): void {
  if (!canSend.value) return
  const text = draft.value
  draft.value = ''
  pastedMultiline.value = false
  emit('send', text)
}

function handleKeydown(evt: Event | KeyboardEvent): void {
  if (!(evt instanceof KeyboardEvent)) return
  if (evt.key === 'Enter' && !evt.shiftKey && !evt.isComposing) {
    evt.preventDefault()
    if (!props.isStreaming) {
      handleSend()
    }
  }
}

function handlePaste(evt: ClipboardEvent): void {
  const pasted = evt.clipboardData?.getData('text/plain') ?? ''
  if (pasted.includes('\n') && /[,，\t]/.test(pasted)) {
    pastedMultiline.value = true
  }
}

function handleFileSelect(uploadFile: UploadFile): void {
  if (!uploadFile.raw) return
  emit('uploadFile', uploadFile.raw)
}

function handleDragEnter(): void {
  dragDepth += 1
  isDragging.value = true
}

function handleDragLeave(): void {
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) {
    isDragging.value = false
  }
}

function handleDrop(evt: DragEvent): void {
  dragDepth = 0
  isDragging.value = false
  const files = evt.dataTransfer?.files
  if (!files || files.length === 0) return
  for (const file of Array.from(files)) {
    emit('uploadFile', file)
  }
}

function handleModeCommand(command: string): void {
  if (command === 'safe_readonly' || command === 'confirm_write' || command === 'auto_write') {
    emit('updateMode', command)
  }
}

function handleModelChange(val: number): void {
  emit('updateModel', Number(val))
}

function fillPrompt(text: string): void {
  draft.value = text
}

defineExpose({
  fillPrompt,
})
</script>

<style scoped>
.agent-composer-input :deep(.el-textarea__inner) {
  border: none;
  background-color: transparent;
  box-shadow: none;
  padding: 0.375rem 0.5rem;
  color: var(--app-text-primary);
}
</style>
