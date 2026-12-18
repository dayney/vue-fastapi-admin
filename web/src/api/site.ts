import { http } from './request'
import type { ApiResponse } from '@/types/api'
import type { ConfigValueType } from './config'

export interface SiteConfigItem {
  id: number
  category: string
  type: string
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

export interface SiteConfigUpdateEntry {
  config_key: string
  value: string | boolean | number
}

export interface SiteConfigBatchUpdatePayload {
  items: SiteConfigUpdateEntry[]
}

export const siteApi = {
  getConfigs() {
    return http.get<ApiResponse<SiteConfigItem[]>>('/site/config')
  },
  saveConfigs(data: SiteConfigBatchUpdatePayload) {
    return http.post<ApiResponse<SiteConfigItem[]>>('/site/config', data)
  },
}
