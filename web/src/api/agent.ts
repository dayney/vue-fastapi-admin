import { i18n } from '@/i18n'
import type {
  AgentApprovalConfirmPayload,
  AgentApprovalConfirmResult,
  AgentAttachment,
  AgentAvailableModel,
  AgentChatStreamPayload,
  AgentConversation,
  AgentConversationCreatePayload,
  AgentConversationUpdatePayload,
  AgentMessage,
  AgentSseApprovalRequiredEvent,
  AgentSseDeltaEvent,
  AgentSseDomainMutatedEvent,
  AgentSseDoneEvent,
  AgentSseErrorEvent,
  AgentSseHandlers,
  AgentSseSessionEvent,
  AgentSseToolResultEvent,
  AgentSseToolStartEvent,
  AgentSuggestion,
} from '@/types/agent'
import type { ApiResponse } from '@/types/api'
import { getRefreshToken, getToken, setToken } from '@/utils/auth'
import { fetchAuthorizedBlob } from './post'
import axiosInstance, { http, resolveResError } from './request'

function getBaseApi(): string {
  return (import.meta.env.VITE_BASE_API || '/api/v1').replace(/\/$/, '')
}

/**
 * 在 SSE fetch 返回 401 时复用刷新令牌逻辑获取新 access_token
 */
async function tryRefreshAccessToken(): Promise<string | null> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) {
    return null
  }
  const response = await fetch(`${getBaseApi()}/base/refresh_token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  })
  if (!response.ok) {
    return null
  }
  const json = (await response.json()) as ApiResponse<{ access_token: string }>
  if (json.code !== 200 || !json.data?.access_token) {
    return null
  }
  setToken(json.data.access_token)
  return json.data.access_token
}

/**
 * 解析单个 SSE 文本块（event + data）并分发至强类型回调
 */
function dispatchSseBlock(rawBlock: string, handlers: AgentSseHandlers): void {
  const lines = rawBlock.split(/\r?\n/)
  let eventName = 'message'
  const dataLines: string[] = []

  for (const line of lines) {
    if (!line || line.startsWith(':')) continue
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart())
    }
  }

  if (dataLines.length === 0) return
  const dataStr = dataLines.join('\n')
  const parsed: unknown = JSON.parse(dataStr)

  switch (eventName) {
    case 'session':
      handlers.onSession?.(parsed as AgentSseSessionEvent)
      break
    case 'delta':
      handlers.onDelta?.(parsed as AgentSseDeltaEvent)
      break
    case 'tool_start':
      handlers.onToolStart?.(parsed as AgentSseToolStartEvent)
      break
    case 'tool_result':
      handlers.onToolResult?.(parsed as AgentSseToolResultEvent)
      break
    case 'approval_required':
      handlers.onApprovalRequired?.(parsed as AgentSseApprovalRequiredEvent)
      break
    case 'domain_mutated':
      handlers.onDomainMutated?.(parsed as AgentSseDomainMutatedEvent)
      break
    case 'done':
      handlers.onDone?.(parsed as AgentSseDoneEvent)
      break
    case 'error':
      handlers.onError?.(parsed as AgentSseErrorEvent)
      break
    default:
      break
  }
}

async function performStreamFetch(
  payload: AgentChatStreamPayload,
  token: string | null,
  signal: AbortSignal,
): Promise<Response> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
  }
  if (token) {
    headers.token = token
  }
  return fetch(`${getBaseApi()}/agent/chat/stream`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    signal,
  })
}

async function readErrorDetail(response: Response): Promise<string> {
  const fallback = resolveResError(response.status)
  try {
    const body = (await response.json()) as { detail?: string; msg?: string }
    return body.detail || body.msg || fallback
  } catch {
    return fallback
  }
}

export const agentApi = {
  getAvailableModels() {
    return http.get<ApiResponse<AgentAvailableModel[]>>('/agent/models/available')
  },

  getSuggestions(routePath?: string) {
    return http.get<ApiResponse<AgentSuggestion[]>>('/agent/suggestions', {
      params: routePath ? { route_path: routePath } : undefined,
    })
  },

  listConversations() {
    return http.get<ApiResponse<AgentConversation[]>>('/agent/conversations')
  },

  createConversation(data: AgentConversationCreatePayload = {}) {
    return http.post<ApiResponse<AgentConversation>>('/agent/conversations', data)
  },

  updateConversation(id: number, data: AgentConversationUpdatePayload) {
    return axiosInstance.patch<never, ApiResponse<AgentConversation>>(
      `/agent/conversations/${id}`,
      data,
    )
  },

  deleteConversation(id: number) {
    return http.delete<ApiResponse<unknown>>(`/agent/conversations/${id}`)
  },

  getMessages(conversationId: number) {
    return http.get<ApiResponse<AgentMessage[]>>(`/agent/conversations/${conversationId}/messages`)
  },

  uploadAttachment(file: File) {
    const formData = new FormData()
    formData.append('file', file)
    return http.post<ApiResponse<AgentAttachment>>('/agent/attachments/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  confirmApproval(approvalUid: string, payload: AgentApprovalConfirmPayload) {
    return http.post<ApiResponse<AgentApprovalConfirmResult>>(
      `/agent/approvals/${approvalUid}/confirm`,
      payload,
    )
  },

  downloadExport(token: string) {
    return fetchAuthorizedBlob(`/agent/exports/${encodeURIComponent(token)}`)
  },

  /**
   * 原生 fetch SSE 流式对话请求：支持 AbortController、401 令牌刷新重试与 8 种标准事件解析
   */
  async streamChat(
    payload: AgentChatStreamPayload,
    handlers: AgentSseHandlers,
    signal: AbortSignal,
  ): Promise<void> {
    let response = await performStreamFetch(payload, getToken(), signal)

    if (response.status === 401) {
      const refreshedToken = await tryRefreshAccessToken()
      if (!refreshedToken) {
        const message = i18n.global.t('agent.errors.unauthorized')
        handlers.onError?.({ code: 401, detail: message })
        throw new Error(message)
      }
      response = await performStreamFetch(payload, refreshedToken, signal)
    }

    if (!response.ok) {
      const detail = await readErrorDetail(response)
      handlers.onError?.({ code: response.status, detail })
      throw new Error(detail)
    }

    if (!response.body) {
      const detail = i18n.global.t('agent.errors.streamFailed', { detail: 'Empty stream body' })
      handlers.onError?.({ code: 500, detail })
      throw new Error(detail)
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''

    try {
      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const blocks = buffer.split(/\r?\n\r?\n/)
        buffer = blocks.pop() ?? ''

        for (const block of blocks) {
          dispatchSseBlock(block, handlers)
        }
      }

      if (buffer.trim()) {
        dispatchSseBlock(buffer, handlers)
      }
    } finally {
      reader.releaseLock()
    }
  },
}
