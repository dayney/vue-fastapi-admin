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
              {{ isDestructive ? '高危' : '写入' }}
            </el-tag>
          </div>
          <p class="text-caption text-fg-muted">
            {{ approval.action_summary || (isDestructive ? '高危操作二次确认' : '待确认写操作') }}
          </p>
        </div>
      </div>

      <el-tag :type="statusTagType" size="small" effect="plain" class="shrink-0">
        {{ statusLabel }}
      </el-tag>
    </div>

    <!-- 只读提示 -->
    <p class="mt-2.5 text-caption text-fg-secondary">
      如需调整信息，请在对话中直接说明
    </p>

    <!-- 中文业务核对清单（所有人可见，主视图零数据库字段名与接口地址） -->
    <div
      v-if="hasDisplayItems"
      class="mt-2.5 divide-y divide-border-subtle rounded-lg border border-border-subtle bg-canvas px-3 py-1"
    >
      <div
        v-for="(item, idx) in approval.display_items"
        :key="`${approval.approval_uid}-disp-${idx}`"
        class="flex items-start justify-between gap-3 py-2 text-caption"
      >
        <span class="shrink-0 text-fg-muted">{{ item.label }}</span>
        <span
          class="min-w-0 break-words text-right text-body leading-snug"
          :class="displayValueClass(item.emphasis)"
        >
          {{ item.value }}
        </span>
      </div>
    </div>

    <!-- 仅超级管理员可见：默认折叠的「技术详情」面板 -->
    <div v-if="showTechSection" class="mt-2.5">
      <button
        type="button"
        class="flex w-full items-center gap-1.5 rounded-lg px-1 py-1 text-left text-caption text-fg-muted transition-colors hover:bg-subtle hover:text-fg-secondary"
        @click="techExpanded = !techExpanded"
      >
        <AppIcon :icon="techExpanded ? 'mdi:chevron-down' : 'mdi:chevron-right'" size="xs" />
        <span>技术详情（接口与原始参数）</span>
      </button>

      <div
        v-if="techExpanded"
        class="mt-1.5 space-y-2 rounded-lg border border-border-subtle bg-subtle/60 p-2.5"
      >
        <div
          v-if="approval.method || approval.path"
          class="flex items-center gap-2 rounded-lg border border-border-subtle bg-canvas px-2.5 py-1.5"
        >
          <span v-if="approval.method" class="shrink-0 text-caption font-semibold text-primary">
            {{ approval.method }}
          </span>
          <code class="min-w-0 truncate text-caption text-fg">{{ approval.path }}</code>
        </div>

        <div v-if="hasParams">
          <div class="mb-1 text-caption font-medium text-fg-secondary">
            查询参数
          </div>
          <pre class="app-scroll max-h-32 overflow-auto rounded-lg border border-border-subtle bg-canvas p-2.5 text-caption text-fg">{{ formattedParams }}</pre>
        </div>

        <div v-if="hasBody">
          <div class="mb-1 text-caption font-medium text-fg-secondary">
            请求参数
          </div>
          <pre class="app-scroll max-h-44 overflow-auto rounded-lg border border-border-subtle bg-canvas p-2.5 text-caption text-fg">{{ formattedBody }}</pre>
        </div>

        <div v-if="hasPreviewData">
          <div class="mb-1 text-caption font-medium text-fg-secondary">
            操作预览摘要
          </div>
          <pre class="app-scroll max-h-36 overflow-auto rounded-lg border border-border-subtle bg-canvas p-2.5 text-caption text-fg">{{ formattedPreviewData }}</pre>
        </div>
      </div>
    </div>

    <!-- 错误提示（失败时附 8 位短参考编号，便于管理员定位完整日志） -->
    <div
      v-if="approval.error_message"
      class="mt-2.5 space-y-1 rounded-lg bg-danger-soft px-2.5 py-2 text-caption text-danger"
    >
      <div>{{ `失败原因：${approval.error_message}` }}</div>
      <div v-if="approval.error_ref_code" class="text-caption text-danger/80">
        {{ `参考编号：${approval.error_ref_code}` }}
      </div>
    </div>

    <!-- 过期提示 -->
    <div
      v-if="effectiveStatus === 'expired'"
      class="mt-2.5 space-y-1 rounded-lg bg-subtle px-2.5 py-2 text-caption text-fg-muted"
    >
      <div>该确认卡片已过期，请重新发起指令</div>
      <div v-if="approval.error_ref_code" class="text-caption text-fg-muted">
        {{ `参考编号：${approval.error_ref_code}` }}
      </div>
    </div>

    <!-- 底部时间与操作按钮 -->
    <div class="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-2.5">
      <span class="text-caption text-fg-muted">
        {{ `过期时间：${formatDateTime(approval.expires_at)}` }}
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
              placeholder="可选：填写拒绝原因"
            />
            <div class="flex justify-end gap-2">
              <el-button size="small" @click="rejectPopoverVisible = false">
                取消
              </el-button>
              <el-button
                size="small"
                type="danger"
                :loading="loading"
                @click="handleReject"
              >
                拒绝
              </el-button>
            </div>
          </div>
          <template #reference>
            <el-button size="small" :disabled="loading">
              拒绝
            </el-button>
          </template>
        </el-popover>

        <el-button
          size="small"
          :type="isDestructive ? 'danger' : 'primary'"
          :loading="loading"
          @click="handleApprove"
        >
          确认执行
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useUserStore } from '@/stores/user'
import type {
  AgentApprovalConfirmPayload,
  AgentApprovalDisplayItem,
  AgentApprovalItem,
  AgentApprovalStatus,
} from '@/types/agent'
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

const userStore = useUserStore()
const rejectPopoverVisible = ref(false)
const rejectReason = ref('')
const techExpanded = ref(false)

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
      return '待确认'
    case 'approved':
      return '已批准'
    case 'executed':
      return '已执行'
    case 'rejected':
      return '已拒绝'
    case 'failed':
      return '执行失败'
    case 'expired':
    default:
      return '已过期'
  }
})

const hasDisplayItems = computed(
  () => Boolean(props.approval.display_items && props.approval.display_items.length > 0),
)

const hasParams = computed(
  () => Boolean(props.approval.params && Object.keys(props.approval.params).length > 0),
)
const hasBody = computed(
  () => Boolean(props.approval.body && Object.keys(props.approval.body).length > 0),
)
const hasPreviewData = computed(
  () => Boolean(props.approval.preview_data && Object.keys(props.approval.preview_data).length > 0),
)

const showTechSection = computed(
  () =>
    userStore.isSuperUser &&
    Boolean(
      props.approval.method ||
        props.approval.path ||
        hasParams.value ||
        hasBody.value ||
        hasPreviewData.value,
    ),
)

const formattedParams = computed(() => JSON.stringify(props.approval.params, null, 2))
const formattedBody = computed(() => JSON.stringify(props.approval.body, null, 2))
const formattedPreviewData = computed(() => JSON.stringify(props.approval.preview_data, null, 2))

function displayValueClass(emphasis: AgentApprovalDisplayItem['emphasis']): string {
  if (emphasis === 'danger') return 'font-medium text-danger'
  if (emphasis === 'muted') return 'text-fg-muted'
  return 'text-fg'
}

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
