<template>
  <div
    class="rounded-xl border p-3.5 transition-colors"
    :class="containerClass"
  >
    <!-- 顶部标题与状态 -->
    <div class="flex items-start justify-between gap-2">
      <div class="flex min-w-0 items-center gap-2">
        <span
          class="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg"
          :class="iconBadgeClass"
        >
          <AppIcon :icon="isDestructive ? 'mdi:alert-outline' : 'mdi:shield-check-outline'" size="sm" />
        </span>
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="truncate text-body font-semibold text-fg">{{ approval.title }}</span>
            <el-tag
              :type="isDestructive ? 'danger' : 'warning'"
              size="small"
              effect="light"
            >
              {{ isDestructive ? t('agent.riskDestructive') : t('agent.riskWrite') }}
            </el-tag>
          </div>
          <p class="text-caption text-fg-muted">
            {{ isDestructive ? t('agent.approval.titleDestructive') : t('agent.approval.titleWrite') }}
          </p>
        </div>
      </div>

      <el-tag :type="statusTagType" size="small" effect="plain" class="shrink-0">
        {{ statusLabel }}
      </el-tag>
    </div>

    <!-- 只读提示 -->
    <p class="mt-2.5 text-caption text-fg-secondary">
      {{ t('agent.approval.readOnlyHint') }}
    </p>

    <!-- 目标接口 -->
    <div class="mt-2.5 flex items-center gap-2 rounded-lg border border-border-subtle bg-subtle px-2.5 py-1.5">
      <span class="shrink-0 text-caption font-semibold text-primary">{{ approval.method }}</span>
      <code class="min-w-0 truncate text-caption text-fg">{{ approval.path }}</code>
    </div>

    <!-- Query 参数预览 -->
    <div v-if="hasParams" class="mt-2.5">
      <div class="mb-1 text-caption font-medium text-fg-secondary">
        {{ t('agent.approval.queryParams') }}
      </div>
      <pre class="app-scroll max-h-32 overflow-auto rounded-lg border border-border-subtle bg-canvas p-2.5 text-caption text-fg">{{ formattedParams }}</pre>
    </div>

    <!-- Body 参数预览 -->
    <div v-if="hasBody" class="mt-2.5">
      <div class="mb-1 text-caption font-medium text-fg-secondary">
        {{ t('agent.approval.requestBody') }}
      </div>
      <pre class="app-scroll max-h-44 overflow-auto rounded-lg border border-border-subtle bg-canvas p-2.5 text-caption text-fg">{{ formattedBody }}</pre>
    </div>

    <!-- 预览摘要 -->
    <div v-if="hasPreviewData" class="mt-2.5">
      <div class="mb-1 text-caption font-medium text-fg-secondary">
        {{ t('agent.approval.previewSummary') }}
      </div>
      <pre class="app-scroll max-h-36 overflow-auto rounded-lg border border-border-subtle bg-canvas p-2.5 text-caption text-fg">{{ formattedPreviewData }}</pre>
    </div>

    <!-- 错误提示 -->
    <div
      v-if="approval.error_message"
      class="mt-2.5 rounded-lg bg-danger-soft px-2.5 py-2 text-caption text-danger"
    >
      {{ t('agent.approval.errorPrefix', { detail: approval.error_message }) }}
    </div>

    <!-- 过期提示 -->
    <div
      v-if="effectiveStatus === 'expired'"
      class="mt-2.5 rounded-lg bg-subtle px-2.5 py-2 text-caption text-fg-muted"
    >
      {{ t('agent.approval.expiredNotice') }}
    </div>

    <!-- 底部时间与操作按钮 -->
    <div class="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-2.5">
      <span class="text-caption text-fg-muted">
        {{ t('agent.approval.expiresAt', { time: formatDateTime(approval.expires_at) }) }}
      </span>

      <div v-if="effectiveStatus === 'pending'" class="flex items-center gap-2">
        <el-popover
          v-model:visible="rejectPopoverVisible"
          placement="top-end"
          :width="240"
          trigger="click"
        >
          <div class="space-y-2">
            <el-input
              v-model="rejectReason"
              type="textarea"
              :rows="2"
              :placeholder="t('agent.approval.rejectPlaceholder')"
            />
            <div class="flex justify-end gap-2">
              <el-button size="small" @click="rejectPopoverVisible = false">
                {{ t('common.cancel') }}
              </el-button>
              <el-button
                size="small"
                type="danger"
                :loading="loading"
                @click="handleReject"
              >
                {{ t('agent.approval.reject') }}
              </el-button>
            </div>
          </div>
          <template #reference>
            <el-button size="small" :disabled="loading">
              {{ t('agent.approval.reject') }}
            </el-button>
          </template>
        </el-popover>

        <el-button
          size="small"
          :type="isDestructive ? 'danger' : 'primary'"
          :loading="loading"
          @click="handleApprove"
        >
          {{ t('agent.approval.approve') }}
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/icon/AppIcon.vue'
import type { AgentApprovalConfirmPayload, AgentApprovalItem, AgentApprovalStatus } from '@/types/agent'
import { formatDateTime } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    approval: AgentApprovalItem
    loading?: boolean
  }>(),
  {
    loading: false,
  },
)

const emit = defineEmits<{
  confirm: [approvalUid: string, payload: AgentApprovalConfirmPayload]
}>()

const { t } = useI18n()
const rejectPopoverVisible = ref(false)
const rejectReason = ref('')

const isDestructive = computed(() => props.approval.risk_level === 'destructive')

const effectiveStatus = computed<AgentApprovalStatus>(() => {
  if (props.approval.status === 'pending' && props.approval.expires_at) {
    const expireTs = Date.parse(props.approval.expires_at)
    if (!Number.isNaN(expireTs) && expireTs <= Date.now()) {
      return 'expired'
    }
  }
  return props.approval.status
})

const containerClass = computed(() => {
  if (effectiveStatus.value === 'pending') {
    return isDestructive.value
      ? 'border-danger/50 bg-danger-soft/40'
      : 'border-warning/50 bg-warning-soft/40'
  }
  return 'border-default bg-surface'
})

const iconBadgeClass = computed(() =>
  isDestructive.value
    ? 'bg-danger-soft text-danger'
    : 'bg-warning-soft text-warning',
)

const statusTagType = computed(() => {
  switch (effectiveStatus.value) {
    case 'pending':
      return isDestructive.value ? 'danger' : 'warning'
    case 'executed':
    case 'approved':
      return 'success'
    case 'failed':
      return 'danger'
    case 'rejected':
    case 'expired':
    default:
      return 'info'
  }
})

const statusLabel = computed(() => {
  switch (effectiveStatus.value) {
    case 'pending':
      return t('agent.approval.statusPending')
    case 'approved':
      return t('agent.approval.statusApproved')
    case 'executed':
      return t('agent.approval.statusExecuted')
    case 'rejected':
      return t('agent.approval.statusRejected')
    case 'failed':
      return t('agent.approval.statusFailed')
    case 'expired':
    default:
      return t('agent.approval.statusExpired')
  }
})

const hasParams = computed(
  () => Boolean(props.approval.params && Object.keys(props.approval.params).length > 0),
)
const hasBody = computed(
  () => Boolean(props.approval.body && Object.keys(props.approval.body).length > 0),
)
const hasPreviewData = computed(
  () => Boolean(props.approval.preview_data && Object.keys(props.approval.preview_data).length > 0),
)

const formattedParams = computed(() => JSON.stringify(props.approval.params, null, 2))
const formattedBody = computed(() => JSON.stringify(props.approval.body, null, 2))
const formattedPreviewData = computed(() => JSON.stringify(props.approval.preview_data, null, 2))

function handleApprove(): void {
  emit('confirm', props.approval.approval_uid, { decision: 'approve' })
}

function handleReject(): void {
  rejectPopoverVisible.value = false
  const trimmed = rejectReason.value.trim()
  emit('confirm', props.approval.approval_uid, {
    decision: 'reject',
    reason: trimmed || undefined,
  })
  rejectReason.value = ''
}
</script>
