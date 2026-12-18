import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'

export interface OnlineSessionItem {
  id: number
  session_id: string
  user_id: number
  username: string
  nickname?: string | null
  dept_name: string
  ip: string
  user_agent: string
  last_active_at: string
  expires_at: string
  created_at: string
  is_current: boolean
}

export interface OnlineSessionQuery extends PageQuery {
  username?: string
  ip?: string
}

export interface ForceLogoutPayload {
  session_id: string
}

export const onlineApi = {
  getList(params: OnlineSessionQuery = {}) {
    return http.get<PaginatedResponse<OnlineSessionItem>>('/online/list', { params })
  },
  forceLogout(data: ForceLogoutPayload) {
    return http.post<ApiResponse<null>>('/online/force_logout', data)
  },
}
