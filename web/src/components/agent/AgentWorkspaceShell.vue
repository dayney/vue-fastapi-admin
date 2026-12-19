<template>
  <!-- 单实例持久化三态 AI 工作台：切换视图模式仅改 CSS/显隐，绝不卸载组件以保持不断流 -->
  <div class="pointer-events-none fixed inset-0 z-50">
    <!-- 1. 收起态：右下角悬浮球入口（全员可见） -->
    <el-tooltip
      v-if="agentStore.viewMode === 'collapsed'"
      :content="t('agent.fabTooltip')"
      placement="left"
    >
      <button
        type="button"
        class="pointer-events-auto fixed bottom-6 right-6 flex h-12 w-12 items-center justify-center rounded-full bg-primary text-fg-inverse shadow-elevated transition-transform hover:scale-105 active:scale-95"
        :aria-label="t('agent.fabTooltip')"
        @click="openDocked"
      >
        <AppIcon
          :icon="agentStore.isStreaming ? 'mdi:loading' : 'carbon:ai-status'"
          size="xl"
          :class="agentStore.isStreaming ? 'animate-spin' : ''"
        />
        <span
          v-if="hasPendingApproval"
          class="absolute -right-0.5 -top-0.5 h-3.5 w-3.5 rounded-full border-2 border-surface bg-danger"
        />
      </button>
    </el-tooltip>

    <!-- 2. 展开态容器：docked / fullscreen 复用同一组件树绝不重建 -->
    <section
      v-show="agentStore.viewMode !== 'collapsed'"
      class="pointer-events-auto flex flex-col overflow-hidden bg-surface shadow-elevated transition-all duration-200"
      :class="panelContainerClass"
      :style="panelInlineStyle"
    >
      <!-- 小窗左上角拖拽缩放手柄 -->
      <div
        v-if="agentStore.viewMode === 'docked'"
        class="absolute left-0 top-0 z-30 flex h-5 w-5 cursor-nwse-resize items-center justify-center text-fg-muted hover:text-primary"
        :title="t('agent.resizeHint')"
        @mousedown.prevent="startResize"
      >
        <AppIcon icon="mdi:resize-bottom-right" size="xs" class="rotate-90" />
      </div>

      <!-- 顶部栏 -->
      <header class="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-default bg-surface px-3">
        <div class="flex min-w-0 items-center gap-2">
          <el-tooltip
            v-if="isFullscreen"
            :content="t('agent.toggleSidebar')"
            placement="bottom"
          >
            <button
              type="button"
              class="flex h-7 w-7 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
              @click="agentStore.toggleSidebar()"
            >
              <AppIcon icon="mdi:dock-left" size="sm" />
            </button>
          </el-tooltip>

          <AppIcon icon="carbon:ai-status" size="md" class="shrink-0 text-primary" />
          <span class="truncate text-subtitle font-semibold text-fg">
            {{ activeHeaderTitle }}
          </span>
          <el-tag
            v-if="agentStore.isStreaming"
            type="primary"
            size="small"
            effect="light"
            class="shrink-0"
          >
            {{ t('agent.streamingLabel') }}
          </el-tag>
        </div>

        <div class="flex shrink-0 items-center gap-1">
          <el-tooltip :content="t('agent.newChat')" placement="bottom">
            <button
              type="button"
              class="flex h-7 w-7 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
              @click="agentStore.startNewConversation()"
            >
              <AppIcon icon="mdi:square-edit-outline" size="sm" />
            </button>
          </el-tooltip>

          <el-tooltip
            :content="isFullscreen ? t('agent.exitFullscreen') : t('agent.expandFullscreen')"
            placement="bottom"
          >
            <button
              type="button"
              class="flex h-7 w-7 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
              @click="toggleFullscreen"
            >
              <AppIcon
                :icon="isFullscreen ? 'mdi:fullscreen-exit' : 'mdi:fullscreen'"
                size="sm"
              />
            </button>
          </el-tooltip>

          <el-tooltip :content="t('agent.collapse')" placement="bottom">
            <button
              type="button"
              class="flex h-7 w-7 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-subtle hover:text-fg"
              @click="agentStore.setViewMode('collapsed')"
            >
              <AppIcon icon="mdi:minus" size="sm" />
            </button>
          </el-tooltip>
        </div>
      </header>

      <!-- 主体区域：左侧历史会话栏 + 右侧对话区 -->
      <div class="flex min-h-0 flex-1 overflow-hidden">
        <AgentSidebar
          v-show="isFullscreen && agentStore.sidebarOpen"
          :conversations="agentStore.conversations"
          :active-id="agentStore.activeConversationId"
          :loading="agentStore.conversationsLoading"
          @create="agentStore.startNewConversation()"
          @select="handleSelectConversation"
          @rename="handleRenameConversation"
          @delete="handleDeleteConversation"
        />

        <!-- 右侧消息流与输入区 -->
        <div class="flex min-w-0 flex-1 flex-col overflow-hidden bg-canvas">
          <!-- 消息加载中 -->
          <div
            v-if="agentStore.messagesLoading"
            class="flex flex-1 items-center justify-center"
          >
            <AppIcon icon="mdi:loading" size="xl" class="animate-spin text-primary" />
          </div>

          <!-- 空会话极简引导态 -->
          <div
            v-else-if="!agentStore.hasMessages"
            class="app-scroll flex flex-1 flex-col items-center justify-center px-6 py-8 text-center"
          >
            <div class="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary-soft text-primary shadow-card">
              <AppIcon icon="custom:logo" size="xl" />
            </div>

            <h2 class="mt-4 text-heading font-semibold text-fg">
              {{ t('agent.emptyGreeting') }}
            </h2>
            <p class="mt-1.5 max-w-md text-balance text-body text-fg-secondary">
              {{ t('agent.emptyHint') }}
            </p>

            <!-- 权限感知快捷指令胶囊（3~4 个） -->
            <div
              v-if="agentStore.suggestions.length > 0"
              class="mt-6 flex max-w-2xl flex-wrap items-center justify-center gap-2.5"
            >
              <button
                v-for="item in agentStore.suggestions"
                :key="item.label"
                type="button"
                class="inline-flex items-center gap-1.5 rounded-full border border-default bg-surface px-4 py-2 text-body text-fg shadow-card transition-colors hover:border-primary hover:bg-primary-soft hover:text-primary"
                @click="handleSuggestionClick(item.prompt)"
              >
                <AppIcon v-if="item.icon" :icon="item.icon" size="sm" class="text-primary" />
                <span>{{ item.label }}</span>
              </button>
            </div>
          </div>

          <!-- 消息流 -->
          <AgentMessageList
            v-else
            :messages="agentStore.messages"
            :is-streaming="agentStore.isStreaming"
            :confirming-map="agentStore.confirmingApprovalUids"
            :can-retry="Boolean(agentStore.lastPrompt)"
            @confirm-approval="handleConfirmApproval"
            @retry="handleRetry"
          />

          <!-- 无可用模型警示 -->
          <div
            v-if="initialized && agentStore.availableModels.length === 0"
            class="mx-4 mb-1 rounded-lg bg-warning-soft px-3 py-1.5 text-center text-caption text-warning"
          >
            {{ t('agent.noModelAvailable') }}
          </div>

          <!-- 底部胶囊输入框 -->
          <div :class="isFullscreen ? 'mx-auto w-full max-w-3xl pb-3' : ''">
            <AgentComposer
              :models="agentStore.availableModels"
              :selected-model-id="agentStore.selectedModelId"
              :execution-mode="agentStore.executionMode"
              :page-context="agentStore.pageContext"
              :pending-attachments="agentStore.pendingAttachments"
              :uploading="agentStore.uploadingAttachment"
              :is-streaming="agentStore.isStreaming"
              @send="handleSend"
              @stop="agentStore.stopStreaming()"
              @upload-file="handleUploadFile"
              @remove-attachment="agentStore.removeAttachment"
              @update-model="agentStore.setSelectedModelId"
              @update-mode="agentStore.setExecutionMode"
            />
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/icon/AppIcon.vue'
import { resolveRouteTitle } from '@/i18n'
import { useAgentStore } from '@/stores/agent'
import type { AgentApprovalConfirmPayload } from '@/types/agent'
import AgentComposer from './AgentComposer.vue'
import AgentMessageList from './AgentMessageList.vue'
import AgentSidebar from './AgentSidebar.vue'

const { t } = useI18n()
const route = useRoute()
const agentStore = useAgentStore()
const initialized = ref(false)

const isFullscreen = computed(() => agentStore.viewMode === 'fullscreen')

const activeHeaderTitle = computed(
  () => agentStore.activeConversation?.title || t('agent.title'),
)

const hasPendingApproval = computed(() =>
  agentStore.messages.some((msg) =>
    msg.approvals?.some((approval) => approval.status === 'pending'),
  ),
)

const panelContainerClass = computed(() =>
  isFullscreen.value
    ? 'fixed inset-0 h-full w-full rounded-none'
    : 'fixed bottom-5 right-5 rounded-2xl border border-default',
)

const panelInlineStyle = computed(() => {
  if (isFullscreen.value) {
    return undefined
  }
  return {
    width: `${agentStore.dockSize.width}px`,
    height: `${agentStore.dockSize.height}px`,
    maxWidth: 'calc(100vw - 24px)',
    maxHeight: 'calc(100vh - 24px)',
  }
})

function syncPageContext(): void {
  const title = resolveRouteTitle(route.meta, route.path) || String(route.name ?? '')
  agentStore.setPageContext({
    route_path: route.path,
    page_name: title,
  })
}

async function openDocked(): Promise<void> {
  agentStore.setViewMode('docked')
  syncPageContext()
  if (!initialized.value) {
    initialized.value = true
    await agentStore.ensureInitialized()
  }
}

function toggleFullscreen(): void {
  agentStore.setViewMode(isFullscreen.value ? 'docked' : 'fullscreen')
}

async function handleSend(text: string): Promise<void> {
  await agentStore.sendMessage(text)
}

async function handleSuggestionClick(prompt: string): Promise<void> {
  await agentStore.sendMessage(prompt)
}

async function handleRetry(): Promise<void> {
  if (!agentStore.lastPrompt) return
  await agentStore.sendMessage(agentStore.lastPrompt)
}

async function handleUploadFile(file: File): Promise<void> {
  await agentStore.uploadAttachment(file).catch(() => undefined)
}

async function handleSelectConversation(id: number): Promise<void> {
  await agentStore.selectConversation(id)
}

async function handleRenameConversation(id: number, title: string): Promise<void> {
  await agentStore.renameConversation(id, title)
}

async function handleDeleteConversation(id: number): Promise<void> {
  await agentStore.deleteConversation(id)
}

async function handleConfirmApproval(
  approvalUid: string,
  payload: AgentApprovalConfirmPayload,
): Promise<void> {
  await agentStore.confirmApproval(approvalUid, payload)
}

// 拖拽左上角缩放小窗
let resizeStartX = 0
let resizeStartY = 0
let resizeStartWidth = 0
let resizeStartHeight = 0

function onResizeMove(evt: MouseEvent): void {
  const deltaX = resizeStartX - evt.clientX
  const deltaY = resizeStartY - evt.clientY
  agentStore.updateDockSize(resizeStartWidth + deltaX, resizeStartHeight + deltaY, false)
}

function onResizeEnd(): void {
  agentStore.updateDockSize(agentStore.dockSize.width, agentStore.dockSize.height, true)
  window.removeEventListener('mousemove', onResizeMove)
  window.removeEventListener('mouseup', onResizeEnd)
}

function startResize(evt: MouseEvent): void {
  resizeStartX = evt.clientX
  resizeStartY = evt.clientY
  resizeStartWidth = agentStore.dockSize.width
  resizeStartHeight = agentStore.dockSize.height
  window.addEventListener('mousemove', onResizeMove)
  window.addEventListener('mouseup', onResizeEnd)
}

watch(
  () => route.path,
  () => {
    syncPageContext()
    if (initialized.value && agentStore.viewMode !== 'collapsed') {
      void agentStore.fetchSuggestions(route.path)
    }
  },
  { immediate: true },
)

onUnmounted(() => {
  window.removeEventListener('mousemove', onResizeMove)
  window.removeEventListener('mouseup', onResizeEnd)
})
</script>
