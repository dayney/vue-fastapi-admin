import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { agentApi } from '@/api/agent'
import type {
  AgentApprovalConfirmPayload,
  AgentApprovalItem,
  AgentAttachment,
  AgentAvailableModel,
  AgentConversation,
  AgentDockSize,
  AgentEphemeralSecret,
  AgentExecutionMode,
  AgentMessage,
  AgentPageContext,
  AgentSuggestion,
  AgentToolCallStep,
  AgentViewMode,
} from '@/types/agent'
import { emitDomainMutated } from '@/utils/eventBus'
import { feedback } from '@/utils/feedback'
import { lStorage } from '@/utils/storage'

const DOCK_SIZE_STORAGE_KEY = 'AGENT_DOCK_SIZE'
const EXECUTION_MODE_STORAGE_KEY = 'AGENT_EXECUTION_MODE'
const DEFAULT_DOCK_WIDTH = 420
const DEFAULT_DOCK_HEIGHT = 620
const MIN_DOCK_WIDTH = 360
const MIN_DOCK_HEIGHT = 460
const MAX_DOCK_WIDTH = 920
const MAX_DOCK_HEIGHT = 900

function clamp(val: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, Math.round(val)))
}

function loadInitialDockSize(): AgentDockSize {
  const stored = lStorage.get<AgentDockSize>(DOCK_SIZE_STORAGE_KEY)
  if (stored && typeof stored.width === 'number' && typeof stored.height === 'number') {
    return {
      width: clamp(stored.width, MIN_DOCK_WIDTH, MAX_DOCK_WIDTH),
      height: clamp(stored.height, MIN_DOCK_HEIGHT, MAX_DOCK_HEIGHT),
    }
  }
  return { width: DEFAULT_DOCK_WIDTH, height: DEFAULT_DOCK_HEIGHT }
}

function loadInitialExecutionMode(): AgentExecutionMode {
  const stored = lStorage.get<AgentExecutionMode>(EXECUTION_MODE_STORAGE_KEY)
  if (stored === 'safe_readonly' || stored === 'confirm_write' || stored === 'auto_write') {
    return stored
  }
  return 'confirm_write'
}

export const useAgentStore = defineStore('agent', () => {
  // 三态视图状态（collapsed / docked / fullscreen）
  const viewMode = ref<AgentViewMode>('collapsed')
  const dockSize = ref<AgentDockSize>(loadInitialDockSize())
  const sidebarOpen = ref(true)

  // 模型与建议胶囊
  const availableModels = ref<AgentAvailableModel[]>([])
  const selectedModelId = ref<number | null>(null)
  const suggestions = ref<AgentSuggestion[]>([])
  const suggestionsLoading = ref(false)
  const modelsLoaded = ref(false)

  // 执行策略与当前页面只读上下文
  const executionMode = ref<AgentExecutionMode>(loadInitialExecutionMode())
  const pageContext = ref<AgentPageContext>({
    route_path: '/',
    page_name: '',
  })

  // 会话与消息
  const conversations = ref<AgentConversation[]>([])
  const conversationsLoading = ref(false)
  const activeConversationId = ref<number | null>(null)
  const messages = ref<AgentMessage[]>([])
  const messagesLoading = ref(false)

  // 附件与流式状态
  const pendingAttachments = ref<AgentAttachment[]>([])
  const uploadingAttachment = ref(false)
  const isStreaming = ref(false)
  const lastPrompt = ref('')
  const confirmingApprovalUids = ref<Record<string, boolean>>({})

  // AbortController 仅在内存保存
  let activeAbortController: AbortController | null = null

  // 阅后即焚敏感信息字典：仅驻留内存，绝不写入 localStorage / sessionStorage
  const ephemeralSecrets = ref<Record<string, AgentEphemeralSecret>>({})

  const activeConversation = computed(
    () => conversations.value.find((c) => c.id === activeConversationId.value) ?? null,
  )

  const selectedModel = computed(
    () => availableModels.value.find((m) => m.id === selectedModelId.value) ?? null,
  )

  const hasMessages = computed(() => messages.value.length > 0)

  function setViewMode(mode: AgentViewMode): void {
    viewMode.value = mode
  }

  function updateDockSize(width: number, height: number, persist = false): void {
    const maxW =
      typeof window !== 'undefined' ? Math.max(MIN_DOCK_WIDTH, window.innerWidth - 32) : MAX_DOCK_WIDTH
    const maxH =
      typeof window !== 'undefined' ? Math.max(MIN_DOCK_HEIGHT, window.innerHeight - 32) : MAX_DOCK_HEIGHT
    const next: AgentDockSize = {
      width: clamp(width, MIN_DOCK_WIDTH, Math.min(MAX_DOCK_WIDTH, maxW)),
      height: clamp(height, MIN_DOCK_HEIGHT, Math.min(MAX_DOCK_HEIGHT, maxH)),
    }
    dockSize.value = next
    if (persist) {
      lStorage.set(DOCK_SIZE_STORAGE_KEY, next, null)
    }
  }

  function setExecutionMode(mode: AgentExecutionMode): void {
    executionMode.value = mode
    lStorage.set(EXECUTION_MODE_STORAGE_KEY, mode, null)
  }

  function setSelectedModelId(modelId: number): void {
    selectedModelId.value = modelId
  }

  function setPageContext(ctx: AgentPageContext): void {
    pageContext.value = ctx
  }

  function toggleSidebar(): void {
    sidebarOpen.value = !sidebarOpen.value
  }

  async function fetchAvailableModels(): Promise<void> {
    const res = await agentApi.getAvailableModels()
    availableModels.value = res.data
    modelsLoaded.value = true

    const currentStillValid = availableModels.value.some((m) => m.id === selectedModelId.value)
    if (!currentStillValid) {
      const defaultModel =
        availableModels.value.find((m) => m.is_default) ?? availableModels.value[0] ?? null
      selectedModelId.value = defaultModel ? defaultModel.id : null
    }
  }

  async function fetchSuggestions(routePath?: string): Promise<void> {
    const targetPath = routePath ?? pageContext.value.route_path
    suggestionsLoading.value = true
    try {
      const res = await agentApi.getSuggestions(targetPath)
      suggestions.value = res.data
    } finally {
      suggestionsLoading.value = false
    }
  }

  async function fetchConversations(): Promise<void> {
    conversationsLoading.value = true
    try {
      const res = await agentApi.listConversations()
      conversations.value = res.data
    } finally {
      conversationsLoading.value = false
    }
  }

  async function ensureInitialized(): Promise<void> {
    const tasks: Promise<unknown>[] = []
    if (!modelsLoaded.value) {
      tasks.push(fetchAvailableModels())
    }
    if (conversations.value.length === 0) {
      tasks.push(fetchConversations())
    }
    tasks.push(fetchSuggestions(pageContext.value.route_path))
    await Promise.allSettled(tasks)
  }

  function startNewConversation(): void {
    if (isStreaming.value) {
      stopStreaming()
    }
    activeConversationId.value = null
    messages.value = []
    pendingAttachments.value = []
    void fetchSuggestions(pageContext.value.route_path)
  }

  async function selectConversation(conversationId: number): Promise<void> {
    if (activeConversationId.value === conversationId && messages.value.length > 0) {
      return
    }
    if (isStreaming.value) {
      stopStreaming()
    }
    activeConversationId.value = conversationId
    messagesLoading.value = true
    try {
      const res = await agentApi.getMessages(conversationId)
      messages.value = res.data
      const conv = conversations.value.find((c) => c.id === conversationId)
      if (conv) {
        executionMode.value = conv.execution_mode
        if (
          conv.model_config_id &&
          availableModels.value.some((m) => m.id === conv.model_config_id)
        ) {
          selectedModelId.value = conv.model_config_id
        }
      }
    } finally {
      messagesLoading.value = false
    }
  }

  async function renameConversation(id: number, title: string): Promise<void> {
    const trimmed = title.trim()
    if (!trimmed) return
    const res = await agentApi.updateConversation(id, { title: trimmed })
    const idx = conversations.value.findIndex((c) => c.id === id)
    if (idx !== -1) {
      conversations.value[idx] = res.data
    }
    feedback.message.success('重命名成功')
  }

  async function deleteConversation(id: number): Promise<void> {
    await agentApi.deleteConversation(id)
    conversations.value = conversations.value.filter((c) => c.id !== id)
    if (activeConversationId.value === id) {
      activeConversationId.value = null
      messages.value = []
    }
    feedback.message.success('会话已删除')
  }

  async function uploadAttachment(file: File): Promise<AgentAttachment> {
    const lowerName = file.name.toLowerCase()
    if (!lowerName.endsWith('.csv') && !lowerName.endsWith('.xlsx')) {
      const msg = '仅支持上传 .csv 或 .xlsx 格式的文件'
      feedback.message.warning(msg)
      throw new Error(msg)
    }
    uploadingAttachment.value = true
    try {
      const res = await agentApi.uploadAttachment(file)
      pendingAttachments.value.push(res.data)
      feedback.message.success(`已附加文件：${res.data.filename}`)
      return res.data
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error)
      feedback.message.error(`附件上传失败：${detail}`)
      throw error
    } finally {
      uploadingAttachment.value = false
    }
  }

  function removeAttachment(fileId: string): void {
    pendingAttachments.value = pendingAttachments.value.filter((item) => item.file_id !== fileId)
  }

  function stopStreaming(): void {
    if (activeAbortController) {
      activeAbortController.abort()
      activeAbortController = null
    }
    isStreaming.value = false
    const last = messages.value[messages.value.length - 1]
    if (last && last.role === 'assistant' && last.status === 'streaming') {
      last.status = 'aborted'
    }
  }

  function upsertConversationSummary(conversationId: number, title: string): void {
    const nowIso = new Date().toISOString()
    const existing = conversations.value.find((c) => c.id === conversationId)
    if (existing) {
      existing.title = title
      existing.last_message_at = nowIso
      conversations.value = [
        existing,
        ...conversations.value.filter((c) => c.id !== conversationId),
      ]
    } else {
      conversations.value.unshift({
        id: conversationId,
        title,
        model_config_id: selectedModelId.value,
        execution_mode: executionMode.value,
        last_message_at: nowIso,
        created_at: nowIso,
      })
    }
  }

  function findApprovalByUid(approvalUid: string): AgentApprovalItem | null {
    for (const msg of messages.value) {
      const matched = msg.approvals?.find((a) => a.approval_uid === approvalUid)
      if (matched) return matched
    }
    return null
  }

  async function sendMessage(rawText: string): Promise<void> {
    const content = rawText.trim()
    if (!content && pendingAttachments.value.length === 0) return
    if (isStreaming.value) return

    const finalContent =
      content || pendingAttachments.value.map((f) => `[${f.filename}]`).join(' ')
    const attachmentIds = pendingAttachments.value.map((a) => a.file_id)
    const sentAttachments = [...pendingAttachments.value]
    pendingAttachments.value = []
    lastPrompt.value = finalContent

    const nowIso = new Date().toISOString()
    const userMessage: AgentMessage = {
      id: `local-user-${Date.now()}`,
      conversation_id: activeConversationId.value,
      role: 'user',
      content: finalContent,
      attachments: sentAttachments,
      created_at: nowIso,
    }
    const assistantMessage: AgentMessage = {
      id: `local-assistant-${Date.now()}`,
      conversation_id: activeConversationId.value,
      role: 'assistant',
      content: '',
      tool_calls: [],
      artifacts: [],
      approvals: [],
      model_code: selectedModel.value?.code ?? '',
      status: 'streaming',
      created_at: nowIso,
    }

    messages.value.push(userMessage, assistantMessage)
    // 通过响应式索引引用，确保流式字段更新实时触发视图渲染
    const streamMsg = messages.value[messages.value.length - 1]!

    const controller = new AbortController()
    activeAbortController = controller
    isStreaming.value = true

    try {
      await agentApi.streamChat(
        {
          conversation_id: activeConversationId.value,
          message: finalContent,
          model_config_id: selectedModelId.value,
          execution_mode: executionMode.value,
          attachment_file_ids: attachmentIds,
          page_context: { ...pageContext.value },
        },
        {
          onSession: (evt) => {
            activeConversationId.value = evt.conversation_id
            userMessage.conversation_id = evt.conversation_id
            streamMsg.conversation_id = evt.conversation_id
            upsertConversationSummary(evt.conversation_id, evt.title)
          },
          onDelta: (evt) => {
            streamMsg.content += evt.content
          },
          onToolStart: (evt) => {
            const list = streamMsg.tool_calls ?? []
            const step: AgentToolCallStep = {
              call_id: evt.call_id,
              name: evt.name,
              risk_level: evt.risk_level,
              summary: evt.summary,
              status: 'running',
            }
            list.push(step)
            streamMsg.tool_calls = list
          },
          onToolResult: (evt) => {
            const list = streamMsg.tool_calls ?? []
            const step = list.find((s) => s.call_id === evt.call_id)
            if (step) {
              step.status = evt.ok ? 'success' : 'error'
              step.ok = evt.ok
              step.result_summary = evt.summary
            }
            if (evt.artifact) {
              streamMsg.artifacts = [...(streamMsg.artifacts ?? []), evt.artifact]
            }
          },
          onApprovalRequired: (evt) => {
            const approval: AgentApprovalItem = {
              approval_uid: evt.approval_uid,
              tool_name: evt.tool_name,
              risk_level: evt.risk_level,
              title: evt.title,
              action_summary: evt.action_summary,
              display_items: evt.display_items,
              method: evt.method,
              path: evt.path,
              params: evt.params,
              body: evt.body,
              preview_data: evt.preview_data,
              error_ref_code: evt.error_ref_code,
              trace_id: evt.trace_id,
              status: 'pending',
              expires_at: evt.expires_at,
            }
            streamMsg.approvals = [...(streamMsg.approvals ?? []), approval]
          },
          onDomainMutated: (evt) => {
            for (const domain of evt.domains) {
              emitDomainMutated(domain)
            }
          },
          onDone: (evt) => {
            streamMsg.id = evt.message_id
            streamMsg.trace_id = evt.trace_id
            streamMsg.prompt_tokens = evt.usage?.prompt_tokens
            streamMsg.completion_tokens = evt.usage?.completion_tokens
            streamMsg.status = 'done'
          },
          onError: (evt) => {
            streamMsg.status = 'error'
            streamMsg.error_detail = evt.detail
            streamMsg.error_ref_code = evt.ref_code
            if (evt.code === 429) {
              feedback.message.warning(
                `请求过于频繁或已达今日上限：${evt.detail}`,
              )
            } else {
              feedback.message.error(
                `对话流异常中断：${evt.detail}`,
              )
            }
          },
        },
        controller.signal,
      )

      if (streamMsg.status === 'streaming') {
        streamMsg.status = 'done'
      }
    } catch (error) {
      if (controller.signal.aborted) {
        streamMsg.status = 'aborted'
      } else {
        streamMsg.status = 'error'
        if (!streamMsg.error_detail) {
          streamMsg.error_detail = error instanceof Error ? error.message : String(error)
        }
      }
    } finally {
      if (activeAbortController === controller) {
        activeAbortController = null
      }
      isStreaming.value = false
    }
  }

  async function confirmApproval(
    approvalUid: string,
    payload: AgentApprovalConfirmPayload,
  ): Promise<void> {
    confirmingApprovalUids.value[approvalUid] = true
    try {
      const res = await agentApi.confirmApproval(approvalUid, payload)
      const data = res.data
      const target = findApprovalByUid(approvalUid)
      if (target) {
        target.status = data.status
        target.result_snapshot = data.result_snapshot
        target.error_message = data.error_message
        target.error_ref_code = data.error_ref_code
        if (data.trace_id) {
          target.trace_id = data.trace_id
        }
        if (data.ephemeral_secret) {
          target.has_ephemeral_secret = true
        }
      }

      // 阅后即焚一次性敏感信息：仅保存在内存字典
      if (data.ephemeral_secret) {
        ephemeralSecrets.value[approvalUid] = data.ephemeral_secret
        const ownerMsg = messages.value.find((m) =>
          m.approvals?.some((a) => a.approval_uid === approvalUid),
        )
        if (ownerMsg) {
          const exists = ownerMsg.artifacts?.some(
            (art) => art.type === 'ephemeral_secret' && art.approval_uid === approvalUid,
          )
          if (!exists) {
            ownerMsg.artifacts = [
              ...(ownerMsg.artifacts ?? []),
              {
                type: 'ephemeral_secret',
                approval_uid: approvalUid,
                title: data.ephemeral_secret.title,
                data: {
                  title: data.ephemeral_secret.title,
                  secret_type: data.ephemeral_secret.type,
                  warning: data.ephemeral_secret.warning,
                },
              },
            ]
          }
        }
      }

      if (data.domain_mutated.length > 0) {
        for (const domain of data.domain_mutated) {
          emitDomainMutated(domain)
        }
      }

      if (payload.decision === 'approve') {
        if (data.status === 'failed') {
          feedback.message.error(
            data.error_message || '执行失败',
          )
        } else {
          feedback.message.success(res.msg || '审批已确认并执行完成')
        }
      } else {
        feedback.message.info(res.msg || '已拒绝该操作')
      }
    } finally {
      confirmingApprovalUids.value[approvalUid] = false
    }
  }

  function getEphemeralSecret(approvalUid?: string): AgentEphemeralSecret | null {
    if (!approvalUid) return null
    return ephemeralSecrets.value[approvalUid] ?? null
  }

  function reset(): void {
    stopStreaming()
    viewMode.value = 'collapsed'
    conversations.value = []
    activeConversationId.value = null
    messages.value = []
    pendingAttachments.value = []
    ephemeralSecrets.value = {}
  }

  return {
    viewMode,
    dockSize,
    sidebarOpen,
    availableModels,
    selectedModelId,
    selectedModel,
    suggestions,
    suggestionsLoading,
    executionMode,
    pageContext,
    conversations,
    conversationsLoading,
    activeConversationId,
    activeConversation,
    messages,
    messagesLoading,
    hasMessages,
    pendingAttachments,
    uploadingAttachment,
    isStreaming,
    lastPrompt,
    confirmingApprovalUids,
    ephemeralSecrets,
    setViewMode,
    updateDockSize,
    setExecutionMode,
    setSelectedModelId,
    setPageContext,
    toggleSidebar,
    fetchAvailableModels,
    fetchSuggestions,
    fetchConversations,
    ensureInitialized,
    startNewConversation,
    selectConversation,
    renameConversation,
    deleteConversation,
    uploadAttachment,
    removeAttachment,
    stopStreaming,
    sendMessage,
    confirmApproval,
    getEphemeralSecret,
    reset,
  }
})
