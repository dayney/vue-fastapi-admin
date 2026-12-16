import { http } from './request'
import type { ApiResponse } from '@/types/api'
import type {
  LoginPayload,
  LoginResult,
  RefreshTokenPayload,
  RefreshTokenResult,
  UpdatePasswordPayload,
  UserInfo,
} from '@/types/auth'
import type { MenuTreeNode } from '@/types/router'

export const authApi = {
  login(data: LoginPayload) {
    return http.post<ApiResponse<LoginResult>>('/base/access_token', data, { noNeedToken: true })
  },
  refreshToken(data: RefreshTokenPayload) {
    return http.post<ApiResponse<RefreshTokenResult>>('/base/refresh_token', data, {
      noNeedToken: true,
      _isRefreshRequest: true,
    })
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
}
