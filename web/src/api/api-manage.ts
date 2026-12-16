import { http } from './request'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import type { ApiCreatePayload, ApiItem, ApiQuery, ApiUpdatePayload } from '@/types/system'

export const apiManageApi = {
  getList(params: ApiQuery = {}) {
    return http.get<PaginatedResponse<ApiItem>>('/api/list', { params })
  },
  create(data: ApiCreatePayload) {
    return http.post<ApiResponse<null>>('/api/create', data)
  },
  update(data: ApiUpdatePayload) {
    return http.post<ApiResponse<null>>('/api/update', data)
  },
  delete(params: { api_id: number }) {
    return http.delete<ApiResponse<null>>('/api/delete', { params })
  },
  refresh() {
    return http.post<ApiResponse<null>>('/api/refresh')
  },
}
