<template>
  <!-- 1. CSV / Excel 导入校验预览卡片 -->
  <div
    v-if="artifact.type === 'import_preview'"
    class="rounded-xl border border-default bg-surface p-3.5"
  >
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2">
        <AppIcon icon="mdi:file-table-outline" size="sm" class="text-primary" />
        <span class="text-body font-semibold text-fg">
          {{ artifact.title || t('agent.artifact.importPreviewTitle') }}
        </span>
      </div>
      <span v-if="artifact.data.source_filename" class="truncate text-caption text-fg-muted">
        {{ artifact.data.source_filename }}
      </span>
    </div>

    <div class="mt-2.5 flex flex-wrap gap-2">
      <el-tag type="info" size="small" effect="light">
        {{ t('agent.artifact.totalRows', { count: artifact.data.total }) }}
      </el-tag>
      <el-tag type="success" size="small" effect="light">
        {{ t('agent.artifact.validRows', { count: artifact.data.valid_count }) }}
      </el-tag>
      <el-tag
        v-if="artifact.data.invalid_count > 0"
        type="danger"
        size="small"
        effect="light"
      >
        {{ t('agent.artifact.errorRows', { count: artifact.data.invalid_count }) }}
      </el-tag>
    </div>

    <!-- 自动识别的表头映射 -->
    <div
      v-if="mappingEntries.length > 0"
      class="mt-2.5 flex flex-wrap items-center gap-1.5 text-caption text-fg-secondary"
    >
      <span class="shrink-0">{{ t('agent.artifact.mappingLabel') }}</span>
      <span
        v-for="[src, target] in mappingEntries"
        :key="src"
        class="rounded border border-border-subtle bg-subtle px-1.5 py-0.5 text-caption text-fg"
      >
        {{ src }} → {{ target }}
      </span>
    </div>

    <!-- 校验预览微表格 -->
    <div v-if="importPreviewColumns.length > 0 && importPreviewRows.length > 0" class="mt-3">
      <el-table
        :data="importPreviewRows"
        size="small"
        border
        max-height="220"
        class="w-full"
      >
        <el-table-column
          v-for="col in importPreviewColumns"
          :key="col"
          :prop="col"
          :label="col"
          min-width="100"
          show-overflow-tooltip
        />
      </el-table>
    </div>

    <!-- 异常行明细 -->
    <div
      v-if="artifact.data.errors && artifact.data.errors.length > 0"
      class="mt-3 space-y-1.5 rounded-lg bg-danger-soft p-2.5"
    >
      <div class="text-caption font-semibold text-danger">
        {{ t('agent.artifact.errorDetailsTitle') }}
      </div>
      <div
        v-for="(err, idx) in artifact.data.errors"
        :key="idx"
        class="text-caption text-fg"
      >
        <span class="font-medium text-danger">{{ t('agent.artifact.rowLabel', { row: err.row }) }}：</span>
        <span v-if="err.username" class="mr-1 font-medium text-fg">{{ err.username }}</span>
        <span>{{ err.message }}</span>
      </div>
    </div>
  </div>

  <!-- 2. 查询结果微表格 -->
  <div
    v-else-if="artifact.type === 'data_table'"
    class="rounded-xl border border-default bg-surface p-3.5"
  >
    <div class="mb-2.5 flex items-center justify-between gap-2">
      <div class="flex items-center gap-2">
        <AppIcon icon="mdi:table" size="sm" class="text-primary" />
        <span class="text-body font-semibold text-fg">
          {{ artifact.title || t('agent.artifact.tableTitle') }}
        </span>
      </div>
      <span v-if="artifact.total !== undefined" class="text-caption text-fg-muted">
        {{ t('agent.artifact.tableTotal', { count: artifact.total }) }}
      </span>
    </div>

    <el-table
      :data="artifact.rows"
      size="small"
      border
      max-height="260"
      class="w-full"
    >
      <el-table-column
        v-for="col in artifact.columns"
        :key="col"
        :prop="col"
        :label="col"
        min-width="100"
        show-overflow-tooltip
      />
    </el-table>
  </div>

  <!-- 3. 导出文件下载卡片 -->
  <div
    v-else-if="artifact.type === 'export_download'"
    class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-default bg-surface p-3.5"
  >
    <div class="flex min-w-0 items-center gap-2.5">
      <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary">
        <AppIcon icon="mdi:file-download-outline" size="md" />
      </span>
      <div class="min-w-0">
        <div class="truncate text-body font-semibold text-fg">
          {{ artifact.data.filename }}
        </div>
        <div class="text-caption text-fg-muted">
          {{ artifact.title || t('agent.artifact.exportTitle') }}
          <span>· {{ formatFileSize(artifact.data.size) }}</span>
        </div>
      </div>
    </div>

    <el-button
      type="primary"
      size="small"
      :loading="downloading"
      @click="handleDownload(artifact.data.token, artifact.data.filename)"
    >
      <AppIcon icon="mdi:download" size="xs" class="mr-1" />
      {{ t('agent.artifact.downloadBtn') }}
    </el-button>
  </div>

  <!-- 4. 阅后即焚一次性敏感信息卡片 -->
  <div
    v-else-if="artifact.type === 'ephemeral_secret'"
    class="rounded-xl border border-warning/60 bg-warning-soft/50 p-3.5"
  >
    <div class="flex items-center gap-2">
      <AppIcon icon="mdi:key-variant" size="sm" class="text-warning" />
      <span class="text-body font-semibold text-fg">
        {{ memorySecret?.title || artifact.data.title || t('agent.artifact.secretTitle') }}
      </span>
    </div>

    <!-- 内存中存在明文时展示遮罩切换 + 一键复制 -->
    <template v-if="memorySecret">
      <p class="mt-1.5 text-caption text-warning">
        {{ memorySecret.warning || t('agent.artifact.secretWarning') }}
      </p>

      <div class="mt-2.5 flex items-center gap-2 rounded-lg border border-default bg-surface px-3 py-2">
        <code class="min-w-0 flex-1 truncate text-body font-semibold text-fg">
          {{ secretRevealed ? memorySecret.value : maskedSecret }}
        </code>

        <el-tooltip
          :content="secretRevealed ? t('agent.artifact.hideSecret') : t('agent.artifact.showSecret')"
          placement="top"
        >
          <el-button
            circle
            size="small"
            text
            @click="secretRevealed = !secretRevealed"
          >
            <AppIcon
              :icon="secretRevealed ? 'mdi:eye-off-outline' : 'mdi:eye-outline'"
              size="sm"
            />
          </el-button>
        </el-tooltip>

        <el-button
          type="primary"
          size="small"
          @click="handleCopySecret(memorySecret.value)"
        >
          <AppIcon icon="mdi:content-copy" size="xs" class="mr-1" />
          {{ t('agent.artifact.copySecret') }}
        </el-button>
      </div>
    </template>

    <!-- 刷新后内存已清空，强制提示敏感信息已隐藏 -->
    <div
      v-else
      class="mt-2 flex items-center gap-2 rounded-lg border border-border-subtle bg-surface px-3 py-2.5 text-caption text-fg-muted"
    >
      <AppIcon icon="mdi:lock-outline" size="sm" class="shrink-0" />
      <span>{{ t('agent.artifact.secretHiddenAfterRefresh') }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { agentApi } from '@/api/agent'
import { triggerBlobDownload } from '@/api/post'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useAgentStore } from '@/stores/agent'
import type { AgentArtifact } from '@/types/agent'
import { feedback } from '@/utils/feedback'

const props = defineProps<{
  artifact: AgentArtifact
}>()

const { t } = useI18n()
const agentStore = useAgentStore()

const downloading = ref(false)
const secretRevealed = ref(false)

const mappingEntries = computed<[string, string][]>(() => {
  if (props.artifact.type !== 'import_preview' || !props.artifact.data.mapped_headers) {
    return []
  }
  return Object.entries(props.artifact.data.mapped_headers)
})

const importPreviewRows = computed<Array<Record<string, unknown>>>(() => {
  if (props.artifact.type !== 'import_preview') return []
  return props.artifact.data.preview_rows ?? []
})

const importPreviewColumns = computed<string[]>(() => {
  if (props.artifact.type !== 'import_preview') return []
  const firstRow = importPreviewRows.value[0]
  return firstRow ? Object.keys(firstRow).filter((k) => !k.startsWith('_')) : []
})

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

const memorySecret = computed(() => {
  if (props.artifact.type !== 'ephemeral_secret') return null
  if (props.artifact.data.hidden_after_refresh) return null
  return agentStore.getEphemeralSecret(props.artifact.approval_uid)
})

const maskedSecret = computed(() => {
  const len = memorySecret.value?.value.length ?? 10
  return '•'.repeat(Math.min(Math.max(len, 8), 16))
})

async function handleDownload(token: string, filename: string): Promise<void> {
  downloading.value = true
  try {
    const blob = await agentApi.downloadExport(token)
    triggerBlobDownload(blob, filename)
    feedback.message.success(t('agent.artifact.downloadSuccess', { name: filename }))
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error)
    feedback.message.error(t('agent.artifact.downloadFailed', { detail }))
  } finally {
    downloading.value = false
  }
}

async function handleCopySecret(value: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(value)
    feedback.message.success(t('agent.artifact.copySuccess'))
  } catch {
    feedback.message.error(t('agent.artifact.copyFailed'))
  }
}
</script>
