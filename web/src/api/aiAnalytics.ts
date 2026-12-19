import { fetchAuthorizedBlob } from './post'
import { http } from './request'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import type {
  AnalyticsBaseQuery,
  AnalyticsDeptQuery,
  AnalyticsExportQuery,
  AnalyticsOverviewOut,
  AnalyticsTrendOut,
  AnalyticsTrendQuery,
  AnalyticsUserQuery,
  DeptRankOut,
  ModelShareOut,
  UserRankItem,
} from '@/types/aiAnalytics'

export const aiAnalyticsApi = {
  getOverview(params: AnalyticsBaseQuery = {}) {
    return http.get<ApiResponse<AnalyticsOverviewOut>>('/ai-analytics/overview', { params })
  },
  getTrend(params: AnalyticsTrendQuery = {}) {
    return http.get<ApiResponse<AnalyticsTrendOut>>('/ai-analytics/trend', { params })
  },
  getDepartments(params: AnalyticsDeptQuery = {}) {
    return http.get<ApiResponse<DeptRankOut>>('/ai-analytics/departments', { params })
  },
  getUsers(params: AnalyticsUserQuery = {}) {
    return http.get<PaginatedResponse<UserRankItem>>('/ai-analytics/users', { params })
  },
  getModels(params: AnalyticsBaseQuery = {}) {
    return http.get<ApiResponse<ModelShareOut>>('/ai-analytics/models', { params })
  },
  exportCsv(params: AnalyticsExportQuery = {}) {
    return fetchAuthorizedBlob('/ai-analytics/export', { ...params })
  },
}
