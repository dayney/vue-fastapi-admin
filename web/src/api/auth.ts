import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'
import type {
  LoginPayload,
  LoginResult,
  RefreshTokenPayload,
  RefreshTokenResult,
  UpdatePasswordPayload,
  UserInfo,
} from '@/types/auth'
import type { MenuTreeNode } from '@/types/router'

export interface CaptchaResult {
  enabled: boolean
  captcha_id: string
  svg: string
}

export interface LoginWithSecurityResult extends LoginResult {
  must_change_password?: boolean
}

export interface LogoutPayload {
  refresh_token?: string
}

export interface MySessionItem {
  id: number
  session_id: string
  ip: string
  user_agent: string
  last_active_at: string
  expires_at: string
  created_at: string
  is_current: boolean
}

export interface MyLoginLogItem {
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

export interface ForceChangePasswordPayload {
  old_password: string
  new_password: string
}

export interface AvatarUploadResult {
  file_id: number
  url: string
}

export type UserPreferences = Record<string, unknown>

export interface LatestUnreadNotice {
  id: number
  title: string
  content: string
  type: number
  is_top: boolean
  publish_time: string | null
  notify_message_id: number
}

export const authApi = {
  login(data: LoginPayload) {
    return http.post<ApiResponse<LoginWithSecurityResult>>('/base/access_token', data, { noNeedToken: true })
  },
  refreshToken(data: RefreshTokenPayload) {
    return http.post<ApiResponse<RefreshTokenResult>>('/base/refresh_token', data, {
      noNeedToken: true,
      _isRefreshRequest: true,
    })
  },
  getCaptcha() {
    return http.get<ApiResponse<CaptchaResult>>('/base/captcha', { noNeedToken: true })
  },
  logout(data?: LogoutPayload) {
    return http.post<ApiResponse<null>>('/base/logout', data ?? {})
  },
  getMySessions() {
    return http.get<ApiResponse<MySessionItem[]>>('/base/my_sessions')
  },
  kickMySession(data: { session_id: string }) {
    return http.post<ApiResponse<null>>('/base/kick_my_session', data)
  },
  getMyLoginLogs(params: PageQuery = {}) {
    return http.get<PaginatedResponse<MyLoginLogItem>>('/base/my_login_logs', { params })
  },
  forceChangePassword(data: ForceChangePasswordPayload) {
    return http.post<ApiResponse<null>>('/base/force_change_password', data)
  },
  getUserInfo() {
    return http.get<ApiResponse<UserInfo>>('/base/userinfo')
  },
  getUserMenu() {
    return http.get<ApiResponse<MenuTreeNode[]>>('/base/usermenu')
  },
  getUserPerms() {
    return http.get<ApiResponse<string[]>>('/base/userperms')
  },
  getUserApi() {
    return http.get<ApiResponse<string[]>>('/base/userapi')
  },
  updatePassword(data: UpdatePasswordPayload) {
    return http.post<ApiResponse<null>>('/base/update_password', data)
  },
  uploadAvatar(file: File) {
    const formData = new FormData()
    formData.append('file', file)
    return http.post<ApiResponse<AvatarUploadResult>>('/file/avatar', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  getPreferences() {
    return http.get<ApiResponse<UserPreferences>>('/user/preferences')
  },
  savePreferences(data: UserPreferences) {
    return http.post<ApiResponse<UserPreferences>>('/user/preferences', data)
  },
  getLatestUnreadNotice() {
    return http.get<ApiResponse<LatestUnreadNotice | null>>('/notice/latest_unread')
  },
  markNotifyRead(id: number) {
    return http.post<ApiResponse<unknown>>('/notify/my/read', { id })
  },
}
