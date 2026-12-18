import { fetchAuthBlob } from './file'
import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'

export interface DictTypeItem {
  id: number
  name: string
  type: string
  status: number
  is_builtin: boolean
  remark: string | null
  created_at: string
  updated_at?: string
}

export interface DictTypeQuery extends PageQuery {
  keyword?: string
  name?: string
  type?: string
  status?: number
}

export interface DictTypeCreatePayload {
  name: string
  type: string
  status: number
  remark?: string | null
}

export interface DictTypeUpdatePayload {
  id: number
  name?: string
  type?: string
  status?: number
  remark?: string | null
}

export interface DictDataItem {
  id: number
  dict_type: string
  label: string
  value: string
  sort: number
  status: number
  color_type: string | null
  css_class: string | null
  label_i18n: Record<string, string> | null
  is_default: boolean
  remark: string | null
  created_at?: string
  updated_at?: string
}

export interface DictDataQuery extends PageQuery {
  dict_type?: string
  label?: string
  status?: number
}

export interface DictDataCreatePayload {
  dict_type: string
  label: string
  value: string
  sort: number
  status: number
  color_type?: string | null
  css_class?: string | null
  label_i18n?: Record<string, string> | null
  is_default: boolean
  remark?: string | null
}

export interface DictDataUpdatePayload {
  id: number
  dict_type?: string
  label?: string
  value?: string
  sort?: number
  status?: number
  color_type?: string | null
  css_class?: string | null
  label_i18n?: Record<string, string> | null
  is_default?: boolean
  remark?: string | null
}

export const dictApi = {
  getTypeList(params: DictTypeQuery = {}) {
    return http.get<PaginatedResponse<DictTypeItem>>('/dict/type/list', { params })
  },
  getType(params: { id: number }) {
    return http.get<ApiResponse<DictTypeItem>>('/dict/type/get', { params })
  },
  createType(data: DictTypeCreatePayload) {
    return http.post<ApiResponse<DictTypeItem>>('/dict/type/create', data)
  },
  updateType(data: DictTypeUpdatePayload) {
    return http.post<ApiResponse<null>>('/dict/type/update', data)
  },
  deleteType(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/dict/type/delete', { params })
  },
  refreshCache() {
    return http.post<ApiResponse<null>>('/dict/refresh')
  },
  exportTypes(params: Pick<DictTypeQuery, 'keyword' | 'status'> = {}) {
    return fetchAuthBlob('/dict/type/export', params)
  },
  getDataList(params: DictDataQuery = {}) {
    return http.get<PaginatedResponse<DictDataItem>>('/dict/data/list', { params })
  },
  getData(params: { id: number }) {
    return http.get<ApiResponse<DictDataItem>>('/dict/data/get', { params })
  },
  createData(data: DictDataCreatePayload) {
    return http.post<ApiResponse<DictDataItem>>('/dict/data/create', data)
  },
  updateData(data: DictDataUpdatePayload) {
    return http.post<ApiResponse<null>>('/dict/data/update', data)
  },
  deleteData(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/dict/data/delete', { params })
  },
}
