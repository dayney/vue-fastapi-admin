<template>
  <div ref="scrollContainerRef" class="app-scroll flex-1 space-y-5 px-4 py-4">
    <div
      v-for="msg in messages"
      :key="msg.id"
      class="mx-auto flex w-full max-w-3xl gap-3"
      :class="msg.role === 'user' ? 'justify-end' : 'justify-start'"
    >
      <!-- 助手头像 -->
      <div
        v-if="msg.role !== 'user'"
        class="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary"
      >
        <AppIcon icon="carbon:ai-status" size="sm" />
      </div>

      <!-- 用户消息气泡 -->
      <div
        v-if="msg.role === 'user'"
        class="max-w-[82%] space-y-2 rounded-2xl bg-primary px-4 py-2.5 text-body text-fg-inverse"
      >
        <div
          v-if="msg.attachments && msg.attachments.length > 0"
          class="flex flex-wrap gap-1.5"
        >
          <span
            v-for="att in msg.attachments"
            :key="att.file_id"
            class="inline-flex items-center gap-1 rounded-md bg-surface/20 px-2 py-0.5 text-caption"
          >
            <AppIcon icon="mdi:paperclip" size="xs" />
            <span class="truncate">{{ att.filename }}</span>
          </span>
        </div>
        <div class="whitespace-pre-wrap break-words leading-relaxed">
          {{ msg.content }}
        </div>
      </div>

      <!-- 助手消息主体 -->
      <div v-else class="min-w-0 flex-1 space-y-3">
        <!-- 可折叠工具执行步骤条 -->
        <div
          v-if="msg.tool_calls && msg.tool_calls.length > 0"
          class="overflow-hidden rounded-xl border border-default bg-surface"
        >
          <button
            type="button"
            class="flex w-full items-center justify-between px-3 py-2 text-left text-caption text-fg-secondary transition-colors hover:bg-subtle"
            @click="toggleTools(msg.id)"
          >
            <span class="flex items-center gap-2">
              <AppIcon
                :icon="hasRunningTool(msg.tool_calls) ? 'mdi:loading' : 'mdi:wrench-outline'"
                size="xs"
                :class="hasRunningTool(msg.tool_calls) ? 'animate-spin text-primary' : 'text-fg-muted'"
              />
              <span class="font-medium">
                {{ `工具执行步骤（${msg.tool_calls.length}）` }}
              </span>
            </span>
            <AppIcon
              :icon="isToolsExpanded(msg.id) ? 'mdi:chevron-up' : 'mdi:chevron-down'"
              size="xs"
            />
          </button>

          <div
            v-show="isToolsExpanded(msg.id)"
            class="space-y-1.5 border-t border-border-subtle bg-canvas px-3 py-2"
          >
            <div
              v-for="step in msg.tool_calls"
              :key="step.call_id"
              class="flex items-start justify-between gap-2 text-caption"
            >
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <AppIcon
                    :icon="toolStatusIcon(resolveStepStatus(step))"
                    size="xs"
                    :class="toolStatusClass(resolveStepStatus(step))"
                  />
                  <span class="font-medium text-fg">{{ step.summary || (userStore.isSuperUser ? step.name : '执行业务查询') }}</span>
                  <code
                    v-if="userStore.isSuperUser && step.name"
                    class="rounded bg-subtle px-1 py-0.5 text-caption text-fg-muted"
                  >
                    {{ step.name }}
                  </code>
                </div>
                <p v-if="step.result_summary" class="mt-0.5 pl-5 text-fg-secondary">
                  {{ step.result_summary }}
                </p>
              </div>
              <el-tag
                v-if="step.risk_level"
                :type="riskTagType(step.risk_level)"
                size="small"
                effect="plain"
                class="shrink-0"
              >
                {{ riskLabel(step.risk_level) }}
              </el-tag>
            </div>
          </div>
        </div>

        <!-- 正文结构化 Markdown 渲染（纯 Vue 模板，零 v-html，防 XSS） -->
        <div
          v-if="msg.content"
          class="text-body leading-relaxed text-fg"
        >
          <template
            v-for="(block, bIdx) in getMarkdownBlocks(msg.id)"
            :key="`${msg.id}-blk-${bIdx}`"
          >
            <pre
              v-if="block.type === 'code'"
              class="my-2 overflow-x-auto rounded-lg border border-default bg-subtle p-3 text-caption text-fg"
            ><code>{{ block.code }}</code></pre>
            <div
              v-else-if="block.type === 'heading'"
              class="mb-1 mt-2 font-semibold"
              :class="block.level === 1 ? 'text-title' : 'text-subtitle'"
            >
              <template v-for="(token, tIdx) in block.tokens" :key="tIdx">
                <code
                  v-if="token.type === 'code'"
                  class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg"
                >{{ token.text }}</code>
                <strong v-else-if="token.type === 'strong'">{{ token.text }}</strong>
                <em v-else-if="token.type === 'em'">{{ token.text }}</em>
                <a
                  v-else-if="token.type === 'link'"
                  :href="token.href"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="text-primary underline"
                >{{ token.text }}</a>
                <template v-else>{{ token.text }}</template>
              </template>
            </div>
            <ul
              v-else-if="block.type === 'ul'"
              class="my-1 list-disc space-y-1 pl-5"
            >
              <li v-for="(itemTokens, iIdx) in block.items" :key="iIdx">
                <template v-for="(token, tIdx) in itemTokens" :key="tIdx">
                  <code
                    v-if="token.type === 'code'"
                    class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg"
                  >{{ token.text }}</code>
                  <strong v-else-if="token.type === 'strong'">{{ token.text }}</strong>
                  <em v-else-if="token.type === 'em'">{{ token.text }}</em>
                  <a
                    v-else-if="token.type === 'link'"
                    :href="token.href"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="text-primary underline"
                  >{{ token.text }}</a>
                  <template v-else>{{ token.text }}</template>
                </template>
              </li>
            </ul>
            <ol
              v-else-if="block.type === 'ol'"
              class="my-1 list-decimal space-y-1 pl-5"
            >
              <li v-for="(itemTokens, iIdx) in block.items" :key="iIdx">
                <template v-for="(token, tIdx) in itemTokens" :key="tIdx">
                  <code
                    v-if="token.type === 'code'"
                    class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg"
                  >{{ token.text }}</code>
                  <strong v-else-if="token.type === 'strong'">{{ token.text }}</strong>
                  <em v-else-if="token.type === 'em'">{{ token.text }}</em>
                  <a
                    v-else-if="token.type === 'link'"
                    :href="token.href"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="text-primary underline"
                  >{{ token.text }}</a>
                  <template v-else>{{ token.text }}</template>
                </template>
              </li>
            </ol>
            <p v-else class="my-1 break-words">
              <template v-for="(token, tIdx) in block.tokens" :key="tIdx">
                <code
                  v-if="token.type === 'code'"
                  class="rounded bg-subtle px-1.5 py-0.5 text-caption text-fg"
                >{{ token.text }}</code>
                <strong v-else-if="token.type === 'strong'">{{ token.text }}</strong>
                <em v-else-if="token.type === 'em'">{{ token.text }}</em>
                <a
                  v-else-if="token.type === 'link'"
                  :href="token.href"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="text-primary underline"
                >{{ token.text }}</a>
                <template v-else>{{ token.text }}</template>
              </template>
            </p>
          </template>
        </div>

        <!-- 流式加载态 -->
        <div
          v-else-if="msg.status === 'streaming'"
          class="flex items-center gap-2 text-caption text-fg-muted"
        >
          <AppIcon icon="mdi:loading" size="xs" class="animate-spin text-primary" />
          <span>正在思考并执行...</span>
        </div>

        <!-- 内嵌制品卡片 -->
        <div v-if="msg.artifacts && msg.artifacts.length > 0" class="space-y-2.5">
          <AgentArtifactCard
            v-for="(artifact, idx) in msg.artifacts"
            :key="`${msg.id}-art-${idx}`"
            :artifact="artifact"
          />
        </div>

        <!-- 内嵌审批确认卡片 -->
        <div v-if="msg.approvals && msg.approvals.length > 0" class="space-y-2.5">
          <AgentApprovalCard
            v-for="approval in msg.approvals"
            :key="approval.approval_uid"
            :approval="approval"
            :loading="Boolean(confirmingMap[approval.approval_uid])"
            @confirm="(uid, payload) => emit('confirmApproval', uid, payload)"
          />
        </div>

        <!-- 中止 / 错误状态 -->
        <div
          v-if="msg.status === 'aborted'"
          class="text-caption text-fg-muted"
        >
          已中止本轮输出
        </div>

        <div
          v-if="msg.status === 'error' && msg.error_detail"
          class="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-danger-soft px-3 py-2 text-caption text-danger"
        >
          <div class="min-w-0 flex-1 space-y-0.5 break-words">
            <div>{{ msg.error_detail }}</div>
            <div v-if="msg.error_ref_code" class="text-caption text-danger/80">
              {{ `参考编号：${msg.error_ref_code}` }}
            </div>
          </div>
          <el-button
            v-if="canRetry"
            size="small"
            type="danger"
            plain
            @click="emit('retry')"
          >
            重试
          </el-button>
        </div>

        <!-- 仅超级管理员可见：Trace ID 与模型编码 -->
        <div
          v-if="userStore.isSuperUser && msg.trace_id && msg.status !== 'streaming'"
          class="flex flex-wrap items-center gap-3 text-caption text-fg-muted"
        >
          <span>{{ `Trace ID: ${msg.trace_id}` }}</span>
          <span v-if="msg.model_code">{{ msg.model_code }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import { useUserStore } from '@/stores/user'
import type {
  AgentApprovalConfirmPayload,
  AgentMessage,
  AgentRiskLevel,
  AgentToolCallStep,
} from '@/types/agent'
import AgentApprovalCard from './AgentApprovalCard.vue'
import AgentArtifactCard from './AgentArtifactCard.vue'

const props = defineProps<{
  messages: AgentMessage[]
  isStreaming: boolean
  confirmingMap: Record<string, boolean>
  canRetry: boolean
}>()

const emit = defineEmits<{
  confirmApproval: [approvalUid: string, payload: AgentApprovalConfirmPayload]
  retry: []
}>()

const userStore = useUserStore()
const scrollContainerRef = ref<HTMLElement | null>(null)
const expandedToolsMap = ref<Record<string, boolean>>({})

function toggleTools(msgId: string | number): void {
  const key = String(msgId)
  expandedToolsMap.value[key] = !expandedToolsMap.value[key]
}

function isToolsExpanded(msgId: string | number): boolean {
  return Boolean(expandedToolsMap.value[String(msgId)])
}

function resolveStepStatus(step: AgentToolCallStep): 'running' | 'success' | 'error' {
  if (step.status) return step.status
  if (step.ok === undefined) return 'running'
  return step.ok ? 'success' : 'error'
}

function hasRunningTool(steps: AgentToolCallStep[]): boolean {
  return steps.some((s) => resolveStepStatus(s) === 'running')
}

function toolStatusIcon(status: 'running' | 'success' | 'error'): string {
  switch (status) {
    case 'running':
      return 'mdi:loading'
    case 'success':
      return 'mdi:check-circle-outline'
    case 'error':
    default:
      return 'mdi:close-circle-outline'
  }
}

function toolStatusClass(status: 'running' | 'success' | 'error'): string {
  switch (status) {
    case 'running':
      return 'animate-spin text-primary'
    case 'success':
      return 'text-success'
    case 'error':
    default:
      return 'text-danger'
  }
}

function riskTagType(level: AgentRiskLevel): 'info' | 'warning' | 'danger' {
  if (level === 'destructive') return 'danger'
  if (level === 'write') return 'warning'
  return 'info'
}

function riskLabel(level: AgentRiskLevel): string {
  if (level === 'destructive') return '高危'
  if (level === 'write') return '写入'
  return '只读'
}

type InlineToken =
  | { type: 'text'; text: string }
  | { type: 'code'; text: string }
  | { type: 'strong'; text: string }
  | { type: 'em'; text: string }
  | { type: 'link'; text: string; href: string }

type MarkdownBlock =
  | { type: 'code'; code: string }
  | { type: 'heading'; level: number; tokens: InlineToken[] }
  | { type: 'ul'; items: InlineToken[][] }
  | { type: 'ol'; items: InlineToken[][] }
  | { type: 'paragraph'; tokens: InlineToken[] }

const INLINE_TOKEN_RE = /`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*|\[([^\]]+)\]\(([^)]+)\)/g

function sanitizeUrl(url: string): string {
  const trimmed = url.trim()
  if (/^(https?:\/\/|\/(?!\/))/i.test(trimmed)) {
    return trimmed
  }
  return ''
}

function parseInlineTokens(line: string): InlineToken[] {
  const tokens: InlineToken[] = []
  let lastIndex = 0
  INLINE_TOKEN_RE.lastIndex = 0

  for (let match = INLINE_TOKEN_RE.exec(line); match !== null; match = INLINE_TOKEN_RE.exec(line)) {
    if (match.index > lastIndex) {
      tokens.push({ type: 'text', text: line.slice(lastIndex, match.index) })
    }

    if (match[1] !== undefined) {
      tokens.push({ type: 'code', text: match[1] })
    } else if (match[2] !== undefined) {
      tokens.push({ type: 'strong', text: match[2] })
    } else if (match[3] !== undefined) {
      tokens.push({ type: 'em', text: match[3] })
    } else if (match[4] !== undefined && match[5] !== undefined) {
      const safeHref = sanitizeUrl(match[5])
      if (safeHref) {
        tokens.push({ type: 'link', text: match[4], href: safeHref })
      } else {
        tokens.push({ type: 'text', text: match[4] })
      }
    }

    lastIndex = INLINE_TOKEN_RE.lastIndex
  }

  if (lastIndex < line.length) {
    tokens.push({ type: 'text', text: line.slice(lastIndex) })
  }
  return tokens
}

/**
 * 纯结构化轻量 Markdown 解析器（输出 AST 节点供 Vue 模板安全渲染，彻底杜绝 v-html 与 XSS）
 */
function parseMarkdownBlocks(raw: string): MarkdownBlock[] {
  const segments = raw.split(/(```[\s\S]*?```)/g)
  const blocks: MarkdownBlock[] = []

  for (const segment of segments) {
    if (segment.startsWith('```') && segment.endsWith('```')) {
      const code = segment.slice(3, -3).replace(/^[a-zA-Z0-9_-]*\r?\n/, '')
      blocks.push({ type: 'code', code })
      continue
    }

    const lines = segment.split(/\r?\n/)
    let activeList: { type: 'ul' | 'ol'; items: InlineToken[][] } | null = null

    const flushList = (): void => {
      if (activeList) {
        blocks.push(activeList)
        activeList = null
      }
    }

    for (const line of lines) {
      const trimmed = line.trim()
      if (!trimmed) {
        flushList()
        continue
      }

      const headingMatch = /^(#{1,3})\s+(.+)$/.exec(trimmed)
      if (headingMatch) {
        flushList()
        const level = headingMatch[1]?.length ?? 3
        blocks.push({
          type: 'heading',
          level,
          tokens: parseInlineTokens(headingMatch[2] ?? ''),
        })
        continue
      }

      const ulMatch = /^[-*]\s+(.+)$/.exec(trimmed)
      if (ulMatch) {
        if (!activeList || activeList.type !== 'ul') {
          flushList()
          activeList = { type: 'ul', items: [] }
        }
        activeList.items.push(parseInlineTokens(ulMatch[1] ?? ''))
        continue
      }

      const olMatch = /^\d+\.\s+(.+)$/.exec(trimmed)
      if (olMatch) {
        if (!activeList || activeList.type !== 'ol') {
          flushList()
          activeList = { type: 'ol', items: [] }
        }
        activeList.items.push(parseInlineTokens(olMatch[1] ?? ''))
        continue
      }

      flushList()
      blocks.push({ type: 'paragraph', tokens: parseInlineTokens(line) })
    }

    flushList()
  }

  return blocks
}

const parsedMarkdownMap = computed<Record<string, MarkdownBlock[]>>(() => {
  const map: Record<string, MarkdownBlock[]> = {}
  for (const msg of props.messages) {
    if (msg.role !== 'user' && msg.content) {
      map[String(msg.id)] = parseMarkdownBlocks(msg.content)
    }
  }
  return map
})

function getMarkdownBlocks(msgId: string | number): MarkdownBlock[] {
  return parsedMarkdownMap.value[String(msgId)] ?? []
}

function scrollToBottom(): void {
  void nextTick(() => {
    const el = scrollContainerRef.value
    if (!el) return
    el.scrollTop = el.scrollHeight
  })
}

watch(
  () => [props.messages.length, props.messages[props.messages.length - 1]?.content],
  () => {
    const el = scrollContainerRef.value
    if (!el) return
    const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    if (distanceToBottom < 180 || props.isStreaming) {
      scrollToBottom()
    }
  },
)

defineExpose({
  scrollToBottom,
})
</script>
