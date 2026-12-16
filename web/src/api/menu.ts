import { http } from './request'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import type {
  MenuControlsData,
  MenuCreatePayload,
  MenuItem,
  MenuQuery,
  MenuUpdatePayload,
} from '@/types/system'

export const menuApi = {
  getList(params: MenuQuery = {}) {
    return http.get<PaginatedResponse<MenuItem>>('/menu/list', { params })
  },
  getControls(params: { menu_id: number }) {
    return http.get<ApiResponse<MenuControlsData>>('/menu/controls', { params })
  },
  create(data: MenuCreatePayload) {
    return http.post<ApiResponse<null>>('/menu/create', data)
  },
  update(data: MenuUpdatePayload) {
    return http.post<ApiResponse<null>>('/menu/update', data)
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/menu/delete', { params })
  },
}
