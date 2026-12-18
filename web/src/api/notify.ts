import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'

export interface NotifyTemplateItem {
  id: number
  code: string
  name: string
  nickname: string
  content: string
  type: number
  params: string[] | null
  status: number
  is_builtin: boolean
  remark: string | null
  created_at?: string
  updated_at?: string
}

export interface NotifyTemplateQuery extends PageQuery {
  code?: string
  name?: string
  type?: number
  status?: number
}

export interface NotifyTemplateCreatePayload {
  code: string
  name: string
  nickname: string
  content: string
  type: number
  params?: string[] | null
  status: number
  remark?: string | null
}

export interface NotifyTemplateUpdatePayload {
  id: number
  code?: string
  name?: string
  nickname?: string
  content?: string
  type?: number
  params?: string[] | null
  status?: number
  remark?: string | null
}

export interface NotifyMessageItem {
  id: number
  user_id: number
  template_id: number | null
  template_code: string
  template_nickname: string
  template_content: string
  template_type: number
  template_params: Record<string, unknown> | null
  read_status: boolean
  read_time: string | null
  created_at: string
}

export interface NotifyMessageQuery extends PageQuery {
  user_id?: number
  template_code?: string
  template_type?: number
  read_status?: boolean
}

export interface MyNotifyQuery extends PageQuery {
  read_status?: boolean
  template_type?: number
}

export const notifyApi = {
  getList(params: NotifyMessageQuery = {}) {
    return http.get<PaginatedResponse<NotifyMessageItem>>('/notify/list', { params })
  },
  getTemplateList(params: NotifyTemplateQuery = {}) {
    return http.get<PaginatedResponse<NotifyTemplateItem>>('/notify/template/list', { params })
  },
  getTemplateById(params: { id: number }) {
    return http.get<ApiResponse<NotifyTemplateItem>>('/notify/template/get', { params })
  },
  createTemplate(data: NotifyTemplateCreatePayload) {
    return http.post<ApiResponse<NotifyTemplateItem>>('/notify/template/create', data)
  },
  updateTemplate(data: NotifyTemplateUpdatePayload) {
    return http.post<ApiResponse<NotifyTemplateItem>>('/notify/template/update', data)
  },
  deleteTemplate(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/notify/template/delete', { params })
  },
  getMyList(params: MyNotifyQuery = {}) {
    return http.get<PaginatedResponse<NotifyMessageItem>>('/notify/my/list', { params })
  },
  getMyUnreadCount() {
    return http.get<ApiResponse<{ count: number }>>('/notify/my/unread_count')
  },
  markRead(data: { id: number }) {
    return http.post<ApiResponse<NotifyMessageItem>>('/notify/my/read', data)
  },
  markAllRead() {
    return http.post<ApiResponse<{ updated: number }>>('/notify/my/read_all')
  },
}
