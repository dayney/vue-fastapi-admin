import { http } from './request'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import type {
  ApiItem,
  MenuControlsData,
  MenuCreatePayload,
  MenuItem,
  MenuQuery,
  MenuUpdatePayload,
} from '@/types/system'

export interface MenuBoundApisData {
  menu_id: number
  api_ids: number[]
  apis: ApiItem[]
}

export interface MenuBindApisPayload {
  menu_id: number
  api_ids: number[]
}

export interface MenuBindApisResult {
  menu_id: number
  api_ids: number[]
}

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
  getApis(params: { menu_id: number }) {
    return http.get<ApiResponse<MenuBoundApisData>>('/menu/apis', { params })
  },
  bindApis(data: MenuBindApisPayload) {
    return http.post<ApiResponse<MenuBindApisResult>>('/menu/bind_apis', data)
  },
}
