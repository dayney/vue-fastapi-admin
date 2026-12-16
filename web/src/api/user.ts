import { http } from './request'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import type { UserCreatePayload, UserItem, UserQuery, UserUpdatePayload } from '@/types/system'

export const userApi = {
  getList(params: UserQuery = {}) {
    return http.get<PaginatedResponse<UserItem>>('/user/list', { params })
  },
  getById(params: { user_id: number }) {
    return http.get<ApiResponse<UserItem>>('/user/get', { params })
  },
  create(data: UserCreatePayload) {
    return http.post<ApiResponse<null>>('/user/create', data)
  },
  update(data: UserUpdatePayload) {
    return http.post<ApiResponse<null>>('/user/update', data)
  },
  delete(params: { user_id: number }) {
    return http.delete<ApiResponse<null>>('/user/delete', { params })
  },
  resetPassword(data: { user_id: number }) {
    return http.post<ApiResponse<null>>('/user/reset_password', data)
  },
}
