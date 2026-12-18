import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'
import { getToken } from '@/utils/auth'

export interface LoginLogItem {
  id: number
  log_type: number
  trace_id: string
  user_id: number | null
  username: string
  result: number
  fail_reason: string | null
  user_ip: string
  user_agent: string
  created_at: string
}

export interface LoginLogQuery extends PageQuery {
  username?: string
  log_type?: number
  result?: number
  user_ip?: string
  start_time?: string
  end_time?: string
}

export interface OperateDiffChange {
  old: unknown
  new: unknown
}

export interface OperateLogExtra extends Record<string, unknown> {
  before?: Record<string, unknown>
  after?: Record<string, unknown>
  changes?: Record<string, OperateDiffChange>
}

export interface OperateLogItem {
  id: number
  trace_id: string
  user_id: number | null
  username: string
  type: string
  sub_type: number
  biz_id: string | null
  action: string
  success: boolean
  extra: OperateLogExtra | null
  request_method: string
  request_url: string
  user_ip: string
  user_agent: string
  created_at: string
}

export interface OperateLogQuery extends PageQuery {
  username?: string
  type?: string
  sub_type?: number
  success?: boolean
  trace_id?: string
  start_time?: string
  end_time?: string
}

export type ErrorProcessStatusValue = 0 | 1 | 2

export interface ErrorLogItem {
  id: number
  trace_id: string
  user_id: number | null
  request_method: string
  request_url: string
  request_params: Record<string, unknown> | null
  user_ip: string
  user_agent: string
  exception_name: string
  exception_message: string
  exception_stack_trace: string
  process_status: ErrorProcessStatusValue
  process_time: string | null
  process_user_id: number | null
  created_at: string
}

export interface ErrorLogQuery extends PageQuery {
  process_status?: ErrorProcessStatusValue
  exception_name?: string
  trace_id?: string
  start_time?: string
  end_time?: string
}

export interface ErrorLogProcessPayload {
  id: number
  process_status: 1 | 2
}

export interface LogDeleteResult {
  deleted_count: number
}

function buildSearchParams(params: Record<string, unknown>): URLSearchParams {
  const searchParams = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') {
      continue
    }
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item !== undefined && item !== null && item !== '') {
          searchParams.append(key, String(item))
        }
      }
      continue
    }
    searchParams.append(key, String(value))
  }
  return searchParams
}

function extractFilename(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  if (utf8Match?.[1]) {
    return decodeURIComponent(utf8Match[1].replace(/["']/g, ''))
  }
  const plainMatch = /filename="?([^";]+)"?/i.exec(disposition)
  return plainMatch?.[1] || fallback
}

async function downloadCsvExport(
  endpoint: string,
  params: Record<string, unknown>,
  fallbackFilename: string,
): Promise<void> {
  const baseApi = (import.meta.env.VITE_BASE_API || '/api/v1').replace(/\/$/, '')
  const normalizedEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`
  const searchParams = buildSearchParams(params)
  const qs = searchParams.toString()
  const url = qs ? `${baseApi}${normalizedEndpoint}?${qs}` : `${baseApi}${normalizedEndpoint}`

  const token = getToken()
  const response = await fetch(url, {
    headers: token ? { token } : {},
  })

  if (!response.ok) {
    let errMsg = `Export failed (${response.status})`
    try {
      const json = (await response.json()) as { msg?: string; detail?: string }
      errMsg = json.msg || json.detail || errMsg
    } catch {
      // 响应非 JSON 时保留 HTTP 状态描述
    }
    throw new Error(errMsg)
  }

  const blob = await response.blob()
  const filename = extractFilename(response.headers.get('content-disposition'), fallbackFilename)
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(objectUrl)
}

export const loginLogApi = {
  getList(params: LoginLogQuery = {}) {
    return http.get<PaginatedResponse<LoginLogItem>>('/loginlog/list', { params })
  },
  exportCsv(params: Omit<LoginLogQuery, 'page' | 'page_size'> = {}) {
    return downloadCsvExport('/loginlog/export', params, 'login_logs.csv')
  },
  delete(params: { id?: number; ids?: number[] }) {
    const searchParams = buildSearchParams(params)
    return http.delete<ApiResponse<LogDeleteResult>>(`/loginlog/delete?${searchParams.toString()}`)
  },
}

export const operateLogApi = {
  getList(params: OperateLogQuery = {}) {
    return http.get<PaginatedResponse<OperateLogItem>>('/operatelog/list', { params })
  },
  getById(params: { id: number }) {
    return http.get<ApiResponse<OperateLogItem>>('/operatelog/get', { params })
  },
  exportCsv(params: Omit<OperateLogQuery, 'page' | 'page_size'> = {}) {
    return downloadCsvExport('/operatelog/export', params, 'operate_logs.csv')
  },
  delete(params: { id?: number; ids?: number[] }) {
    const searchParams = buildSearchParams(params)
    return http.delete<ApiResponse<LogDeleteResult>>(`/operatelog/delete?${searchParams.toString()}`)
  },
}

export const errorLogApi = {
  getList(params: ErrorLogQuery = {}) {
    return http.get<PaginatedResponse<ErrorLogItem>>('/errorlog/list', { params })
  },
  getById(params: { id: number }) {
    return http.get<ApiResponse<ErrorLogItem>>('/errorlog/get', { params })
  },
  process(data: ErrorLogProcessPayload) {
    return http.post<ApiResponse<ErrorLogItem>>('/errorlog/process', data)
  },
  exportCsv(params: Omit<ErrorLogQuery, 'page' | 'page_size'> = {}) {
    return downloadCsvExport('/errorlog/export', params, 'error_logs.csv')
  },
}
