import type {
  AIModelCreatePayload,
  AIModelItem,
  AIModelQuery,
  AIModelTestPayload,
  AIModelTestResult,
  AIModelUpdatePayload,
} from '@/types/agent'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import { http } from './request'

export const aiModelApi = {
  getList(params: AIModelQuery = {}) {
    return http.get<PaginatedResponse<AIModelItem>>('/ai-model/list', { params })
  },
  getById(id: number) {
    return http.get<ApiResponse<AIModelItem>>('/ai-model/get', { params: { id } })
  },
  create(data: AIModelCreatePayload) {
    return http.post<ApiResponse<AIModelItem>>('/ai-model/create', data)
  },
  update(data: AIModelUpdatePayload) {
    return http.post<ApiResponse<AIModelItem>>('/ai-model/update', data)
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<unknown>>('/ai-model/delete', { params })
  },
  test(data: AIModelTestPayload) {
    return http.post<ApiResponse<AIModelTestResult>>('/ai-model/test', data)
  },
}
