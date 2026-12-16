import { http } from './request'
import type { PaginatedResponse } from '@/types/api'
import type { AuditLogItem, AuditLogQuery } from '@/types/system'

export const auditLogApi = {
  getList(params: AuditLogQuery = {}) {
    return http.get<PaginatedResponse<AuditLogItem>>('/auditlog/list', { params })
  },
}
