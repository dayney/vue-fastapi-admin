export type AIModelProviderType = 'gemini_openai' | 'openai_compatible' | 'ollama' | 'vllm'

export type AIModelCurrency = 'USD' | 'CNY'

export interface AIModelItem {
  id: number
  code: string
  name: string
  provider_type: AIModelProviderType
  base_url: string
  model_name: string
  api_key_masked: string
  has_api_key: boolean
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
  created_by: number | null
  updated_by: number | null
  created_at: string
  updated_at: string
}

export interface AIModelQuery {
  page?: number
  page_size?: number
  keyword?: string
  provider_type?: AIModelProviderType
  status?: number
}

export interface AIModelCreatePayload {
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

export interface AIModelUpdatePayload extends AIModelCreatePayload {
  id: number
}

export interface AIModelTestPayload {
  id?: number
  base_url?: string
  model_name?: string
  api_key?: string
  is_local?: boolean
  use_proxy?: boolean
  timeout_seconds?: number
}

export interface AIModelTestResult {
  ok: boolean
  latency_ms: number
  model_reply: string
  error_detail: string
}

/* ==================== Phase 4: AI 助手工作台强类型定义 ==================== */

/** 工作台三态视图模式 */
export type AgentViewMode = 'collapsed' | 'docked' | 'fullscreen'

/** 执行风险策略模式 */
export type AgentExecutionMode = 'safe_readonly' | 'confirm_write' | 'auto_write'

/** 风险分级 */
export type AgentRiskLevel = 'read' | 'write' | 'destructive'

/** 消息角色 */
export type AgentMessageRole = 'user' | 'assistant' | 'tool'

/** 审批单状态 */
export type AgentApprovalStatus =
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'executed'
  | 'failed'
  | 'expired'

/** 可用轻量模型选项（无密钥等敏感字段） */
export interface AgentAvailableModel {
  id: number
  code: string
  name: string
  provider_type: AIModelProviderType
  is_local: boolean
  is_default: boolean
  supports_tools: boolean
  admin_only: boolean
}

/** 权限感知快捷指令胶囊 */
export interface AgentSuggestion {
  label: string
  prompt: string
  icon: string
}

/** 当前页面只读上下文（严格对齐后端 AgentPageContext） */
export interface AgentPageContext {
  route_path: string
  page_name: string
  dept_id?: number | null
  selected_ids?: number[]
  extra?: Record<string, unknown>
}

/** 已上传待导入附件元信息（严格对齐后端 AgentAttachmentOut） */
export interface AgentAttachment {
  file_id: string
  filename: string
  size: number
  mime_type: string
  ext?: '.csv' | '.xlsx'
  row_count?: number
  columns?: string[]
  preview_rows?: Array<Record<string, unknown>>
}

/** 会话记录 */
export interface AgentConversation {
  id: number
  title: string
  model_config_id: number | null
  execution_mode: AgentExecutionMode
  last_message_at: string
  created_at: string
  updated_at?: string
}

/** 创建会话入参 */
export interface AgentConversationCreatePayload {
  title?: string
  model_config_id?: number | null
  execution_mode?: AgentExecutionMode
}

/** 更新会话入参 */
export interface AgentConversationUpdatePayload {
  title?: string
  model_config_id?: number | null
  execution_mode?: AgentExecutionMode
}

/** 工具调用步骤记录（实时 SSE 含 status/risk_level；历史回放仅含 call_id/name/ok/summary） */
export interface AgentToolCallStep {
  call_id: string
  name: string
  risk_level?: AgentRiskLevel
  summary: string
  status?: 'running' | 'success' | 'error'
  ok?: boolean
  result_summary?: string
}

/** 导入预览校验行错误 */
export interface AgentImportErrorRow {
  row: number
  username?: string
  message: string
}

/** CSV/Excel 导入校验预览制品数据（对齐 tool_registry.normalize_and_preview_users_import_data） */
export interface AgentImportPreviewData {
  normalized_file_id?: string
  source_filename?: string
  mapped_headers?: Record<string, string>
  missing_required_columns?: string[]
  total: number
  valid_count: number
  invalid_count: number
  preview_rows?: Array<Record<string, unknown>>
  errors?: AgentImportErrorRow[]
}

/** 导出文件下载制品数据（对齐 tool_registry 导出签发结构） */
export interface AgentExportFileData {
  token: string
  download_url: string
  filename: string
  size: number
  media_type?: string
  expires_at?: string
}

/** 阅后即焚一次性敏感信息（仅存内存，严禁持久化） */
export interface AgentEphemeralSecret {
  type: 'password' | 'secret' | string
  title: string
  tool_name?: string
  value: string
  warning: string
}

/** 结构化制品（判别联合，严格对齐后端 orchestrator.py） */
export type AgentArtifact =
  | { type: 'import_preview'; title?: string; data: AgentImportPreviewData }
  | {
      type: 'data_table'
      title?: string
      columns: string[]
      rows: Array<Record<string, unknown>>
      total?: number
    }
  | { type: 'export_download'; title?: string; data: AgentExportFileData }
  | {
      type: 'ephemeral_secret'
      title?: string
      approval_uid?: string
      data: {
        title: string
        secret_type?: string
        warning?: string
        hidden_after_refresh?: boolean
      }
    }

/** 面向业务用户的审批核对项（由后端权威翻译，禁止直接暴露数据库字段名） */
export interface AgentApprovalDisplayItem {
  label: string
  value: string
  emphasis?: 'normal' | 'danger' | 'muted'
}

/** 审批卡片数据（非超管服务端已裁剪技术字段） */
export interface AgentApprovalItem {
  approval_uid: string
  tool_name?: string
  risk_level: Exclude<AgentRiskLevel, 'read'>
  title: string
  action_summary?: string
  display_items?: AgentApprovalDisplayItem[]
  method?: string
  path?: string
  params?: Record<string, unknown> | null
  body?: Record<string, unknown> | null
  preview_data?: AgentImportPreviewData | Record<string, unknown> | null
  status: AgentApprovalStatus
  result_snapshot?: Record<string, unknown> | null
  error_message?: string | null
  error_ref_code?: string
  trace_id?: string
  expires_at: string
  confirmed_at?: string | null
  executed_at?: string | null
  /** 标记此审批曾产生过一次性敏感凭证，刷新后提示已自动隐藏 */
  has_ephemeral_secret?: boolean
}

/** 审批确认请求体（统一只读，禁止回传篡改参数） */
export interface AgentApprovalConfirmPayload {
  decision: 'approve' | 'reject'
  reason?: string
}

/** 审批确认响应数据（严格对齐后端 AgentApprovalConfirmOut） */
export interface AgentApprovalConfirmResult {
  approval_uid: string
  status: AgentApprovalStatus
  ok: boolean
  summary: string
  result_snapshot?: Record<string, unknown> | null
  error_message?: string | null
  error_ref_code?: string
  domain_mutated: string[]
  ephemeral_secret?: AgentEphemeralSecret | null
  trace_id?: string
}

/** Token 用量 */
export interface AgentTokenUsage {
  prompt_tokens: number
  completion_tokens: number
}

/** 会话消息（前端统一视图模型） */
export interface AgentMessage {
  id: number | string
  conversation_id: number | null
  role: AgentMessageRole
  content: string
  attachments?: AgentAttachment[]
  tool_calls?: AgentToolCallStep[]
  artifacts?: AgentArtifact[]
  approvals?: AgentApprovalItem[]
  model_code?: string
  trace_id?: string
  error_ref_code?: string
  prompt_tokens?: number
  completion_tokens?: number
  status?: 'streaming' | 'done' | 'error' | 'aborted'
  error_detail?: string
  created_at: string
}

/** 对话流式请求入参 */
export interface AgentChatStreamPayload {
  conversation_id?: number | null
  message: string
  model_config_id?: number | null
  execution_mode: AgentExecutionMode
  attachment_file_ids: string[]
  page_context?: AgentPageContext
}

/* ==================== 8 种标准 SSE 事件契约 ==================== */

export interface AgentSseSessionEvent {
  conversation_id: number
  title: string
}

export interface AgentSseDeltaEvent {
  content: string
}

export interface AgentSseToolStartEvent {
  call_id: string
  name: string
  risk_level: AgentRiskLevel
  summary: string
}

export interface AgentSseToolResultEvent {
  call_id: string
  name: string
  ok: boolean
  summary: string
  artifact?: AgentArtifact | null
}

export interface AgentSseApprovalRequiredEvent {
  approval_uid: string
  tool_name?: string
  risk_level: Exclude<AgentRiskLevel, 'read'>
  title: string
  action_summary?: string
  display_items?: AgentApprovalDisplayItem[]
  method?: string
  path?: string
  params?: Record<string, unknown> | null
  body?: Record<string, unknown> | null
  preview_data?: AgentImportPreviewData | Record<string, unknown> | null
  error_ref_code?: string
  trace_id?: string
  expires_at: string
}

export interface AgentSseDomainMutatedEvent {
  domains: string[]
}

export interface AgentSseDoneEvent {
  message_id: number
  trace_id?: string
  usage?: AgentTokenUsage
}

export interface AgentSseErrorEvent {
  code: number
  detail: string
  ref_code?: string
}

export interface AgentSseHandlers {
  onSession?: (payload: AgentSseSessionEvent) => void
  onDelta?: (payload: AgentSseDeltaEvent) => void
  onToolStart?: (payload: AgentSseToolStartEvent) => void
  onToolResult?: (payload: AgentSseToolResultEvent) => void
  onApprovalRequired?: (payload: AgentSseApprovalRequiredEvent) => void
  onDomainMutated?: (payload: AgentSseDomainMutatedEvent) => void
  onDone?: (payload: AgentSseDoneEvent) => void
  onError?: (payload: AgentSseErrorEvent) => void
}

/** 工作台持久化小窗尺寸 */
export interface AgentDockSize {
  width: number
  height: number
}
