import { http } from './request'
import type { ApiResponse } from '@/types/api'
import type { DeptCreatePayload, DeptItem, DeptQuery, DeptUpdatePayload } from '@/types/system'

export const deptApi = {
  getList(params: DeptQuery = {}) {
    return http.get<ApiResponse<DeptItem[]>>('/dept/list', { params })
  },
  getById(params: { id: number }) {
    return http.get<ApiResponse<DeptItem>>('/dept/get', { params })
  },
  create(data: DeptCreatePayload) {
    return http.post<ApiResponse<null>>('/dept/create', data)
  },
  update(data: DeptUpdatePayload) {
    return http.post<ApiResponse<null>>('/dept/update', data)
  },
  delete(params: { dept_id: number }) {
    return http.delete<ApiResponse<null>>('/dept/delete', { params })
  },
}
