import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'

export interface JobHandlerOption {
  name: string
  label: string
  description: string
}

export interface JobItem {
  id: number
  name: string
  handler_name: string
  handler_param: Record<string, unknown> | null
  cron_expression: string
  status: number
  retry_count: number
  retry_interval: number
  monitor_timeout: number
  remark: string | null
  next_run_time: string
  created_at?: string
  updated_at?: string
}

export interface JobQuery extends PageQuery {
  name?: string
  handler_name?: string
  status?: number
}

export interface JobCreatePayload {
  name: string
  handler_name: string
  handler_param?: Record<string, unknown>
  cron_expression: string
  status: number
  retry_count: number
  retry_interval: number
  monitor_timeout: number
  remark?: string | null
}

export interface JobUpdatePayload {
  id: number
  name?: string
  handler_name?: string
  handler_param?: Record<string, unknown>
  cron_expression?: string
  status?: number
  retry_count?: number
  retry_interval?: number
  monitor_timeout?: number
  remark?: string | null
}

export interface JobLogItem {
  id: number
  job_id: number
  handler_name: string
  handler_param: Record<string, unknown> | null
  begin_time: string
  end_time: string | null
  duration: number
  status: number
  result: string | null
}

export interface JobLogQuery extends PageQuery {
  job_id?: number
  handler_name?: string
  status?: number
  start_time?: string
  end_time?: string
}

export const jobApi = {
  getList(params: JobQuery = {}) {
    return http.get<PaginatedResponse<JobItem>>('/job/list', { params })
  },
  getHandlers() {
    return http.get<ApiResponse<JobHandlerOption[]>>('/job/handlers')
  },
  create(data: JobCreatePayload) {
    return http.post<ApiResponse<JobItem>>('/job/create', data)
  },
  update(data: JobUpdatePayload) {
    return http.post<ApiResponse<JobItem>>('/job/update', data)
  },
  toggleStatus(data: { id: number; status?: number }) {
    return http.post<ApiResponse<JobItem>>('/job/toggle_status', data)
  },
  run(data: { id: number }) {
    return http.post<ApiResponse<JobLogItem>>('/job/run', data, { timeout: 60000 })
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/job/delete', { params })
  },
  getLogs(params: JobLogQuery = {}) {
    return http.get<PaginatedResponse<JobLogItem>>('/job/logs', { params })
  },
}
