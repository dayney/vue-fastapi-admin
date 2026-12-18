import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'

export type NoticeTargetScope = 'all' | 'dept' | 'role' | 'user'

export interface NoticeItem {
  id: number
  title: string
  content: string
  type: number
  status: number
  is_top: boolean
  target_scope: NoticeTargetScope
  target_ids: number[] | null
  publish_time: string | null
  created_at?: string
  updated_at?: string
}

export interface NoticeQuery extends PageQuery {
  title?: string
  type?: number
  status?: number
}

export interface NoticeCreatePayload {
  title: string
  content: string
  type: number
  status: number
  is_top: boolean
  target_scope: NoticeTargetScope
  target_ids: number[] | null
}

export interface NoticeUpdatePayload {
  id: number
  title?: string
  content?: string
  type?: number
  status?: number
  is_top?: boolean
  target_scope?: NoticeTargetScope
  target_ids?: number[] | null
}

export interface NoticePublishPayload {
  id: number
  target_scope?: NoticeTargetScope
  target_ids?: number[] | null
}

export interface NoticePublishResult {
  notice: NoticeItem
  target_count: number
}

export interface LatestUnreadNotice extends NoticeItem {
  notify_message_id: number
}

export const noticeApi = {
  getList(params: NoticeQuery = {}) {
    return http.get<PaginatedResponse<NoticeItem>>('/notice/list', { params })
  },
  getById(params: { id: number }) {
    return http.get<ApiResponse<NoticeItem>>('/notice/get', { params })
  },
  create(data: NoticeCreatePayload) {
    return http.post<ApiResponse<NoticeItem>>('/notice/create', data)
  },
  update(data: NoticeUpdatePayload) {
    return http.post<ApiResponse<NoticeItem>>('/notice/update', data)
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/notice/delete', { params })
  },
  publish(data: NoticePublishPayload) {
    return http.post<ApiResponse<NoticePublishResult>>('/notice/publish', data)
  },
  getLatestUnread() {
    return http.get<ApiResponse<LatestUnreadNotice | null>>('/notice/latest_unread')
  },
}
