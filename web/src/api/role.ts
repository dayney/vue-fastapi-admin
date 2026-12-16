import { http } from './request'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import type {
  RoleAuthorizedData,
  RoleAuthorizePayload,
  RoleCreatePayload,
  RoleItem,
  RoleQuery,
  RoleUpdatePayload,
} from '@/types/system'

export const roleApi = {
  getList(params: RoleQuery = {}) {
    return http.get<PaginatedResponse<RoleItem>>('/role/list', { params })
  },
  create(data: RoleCreatePayload) {
    return http.post<ApiResponse<null>>('/role/create', data)
  },
  update(data: RoleUpdatePayload) {
    return http.post<ApiResponse<null>>('/role/update', data)
  },
  delete(params: { role_id: number }) {
    return http.delete<ApiResponse<null>>('/role/delete', { params })
  },
  getAuthorized(params: { id: number }) {
    return http.get<ApiResponse<RoleAuthorizedData>>('/role/authorized', { params })
  },
  updateAuthorized(data: RoleAuthorizePayload) {
    return http.post<ApiResponse<null>>('/role/authorized', data)
  },
}
