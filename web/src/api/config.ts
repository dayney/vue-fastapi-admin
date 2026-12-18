import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'

export type ConfigValueType = 'string' | 'number' | 'boolean' | 'json'

export type ConfigKind = 'builtin' | 'custom'

export interface ConfigItem {
  id: number
  category: string
  type: ConfigKind
  name: string
  config_key: string
  value: string
  value_type: ConfigValueType
  is_builtin: boolean
  is_public: boolean
  visible: boolean
  remark: string | null
  created_at?: string
  updated_at?: string
}

export interface ConfigQuery extends PageQuery {
  category?: string
  name?: string
  config_key?: string
  visible?: boolean
}

export interface ConfigCreatePayload {
  category: string
  type: ConfigKind
  name: string
  config_key: string
  value: string
  value_type: ConfigValueType
  is_public: boolean
  visible: boolean
  remark?: string | null
}

export interface ConfigUpdatePayload {
  id: number
  category?: string
  type?: ConfigKind
  name?: string
  config_key?: string
  value?: string
  value_type?: ConfigValueType
  is_public?: boolean
  visible?: boolean
  remark?: string | null
}

export const configApi = {
  getList(params: ConfigQuery = {}) {
    return http.get<PaginatedResponse<ConfigItem>>('/config/list', { params })
  },
  getById(params: { id: number }) {
    return http.get<ApiResponse<ConfigItem>>('/config/get', { params })
  },
  create(data: ConfigCreatePayload) {
    return http.post<ApiResponse<ConfigItem>>('/config/create', data)
  },
  update(data: ConfigUpdatePayload) {
    return http.post<ApiResponse<null>>('/config/update', data)
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/config/delete', { params })
  },
  refreshCache() {
    return http.post<ApiResponse<null>>('/config/refresh')
  },
}
