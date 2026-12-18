import { fetchAuthorizedBlob } from './post'
import { http } from './request'
import type { ApiResponse, PaginatedResponse } from '@/types/api'
import type { ImportResult } from '@/types/common'
import type {
  ResetPasswordPayload,
  ResetPasswordResult,
  UserCreatePayload,
  UserItem,
  UserQuery,
  UserUpdatePayload,
} from '@/types/system'

export interface UserPostBrief {
  id: number
  code: string
  name: string
  status?: number
}

export interface UserWithPostsItem extends UserItem {
  posts?: UserPostBrief[]
  post_ids?: number[]
}

export interface UserBatchStatusPayload {
  user_ids: number[]
  status: 0 | 1
}

export interface UserBatchStatusResult {
  updated_count: number
}

export interface UserBatchDeletePayload {
  user_ids: number[]
}

export interface UserBatchDeleteResult {
  deleted_count: number
}

export const userApi = {
  getList(params: UserQuery = {}) {
    return http.get<PaginatedResponse<UserWithPostsItem>>('/user/list', { params })
  },
  getById(params: { user_id: number }) {
    return http.get<ApiResponse<UserWithPostsItem>>('/user/get', { params })
  },
  create(data: UserCreatePayload) {
    return http.post<ApiResponse<null>>('/user/create', data)
  },
  update(data: UserUpdatePayload) {
    return http.post<ApiResponse<null>>('/user/update', data)
  },
  delete(params: { user_id: number }) {
    return http.delete<ApiResponse<null>>('/user/delete', { params })
  },
  resetPassword(data: ResetPasswordPayload) {
    return http.post<ApiResponse<ResetPasswordResult>>('/user/reset_password', data)
  },
  batchStatus(data: UserBatchStatusPayload) {
    return http.post<ApiResponse<UserBatchStatusResult>>('/user/batch_status', data)
  },
  batchDelete(data: UserBatchDeletePayload) {
    return http.post<ApiResponse<UserBatchDeleteResult>>('/user/batch_delete', data)
  },
  downloadImportTemplate() {
    return fetchAuthorizedBlob('/user/import_template')
  },
  importUsers(file: File) {
    const formData = new FormData()
    formData.append('file', file)
    return http.post<ApiResponse<ImportResult>>('/user/import', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  exportUsers(params: Omit<UserQuery, 'page' | 'page_size'> = {}) {
    return fetchAuthorizedBlob('/user/export', params)
  },
}
