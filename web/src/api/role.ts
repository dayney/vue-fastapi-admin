import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'
import type {
  DeptBrief,
  RoleAuthorizedData,
  RoleAuthorizePayload,
  RoleCreatePayload,
  RoleItem,
  RoleQuery,
  RoleUpdatePayload,
} from '@/types/system'

export interface RoleDataScopePayload {
  role_id: number
  data_scope: number
  data_scope_dept_ids: number[] | null
}

export interface RoleMembersQuery extends PageQuery {
  role_id: number
  username?: string
  status?: number
}

export interface RoleMemberItem {
  id: number
  username: string
  alias?: string | null
  nickname?: string | null
  email: string
  phone?: string | null
  status: number
  dept_id?: number | null
  dept?: DeptBrief | Record<string, never> | null
  created_at?: string
}

export interface RoleMembersActionPayload {
  role_id: number
  user_ids: number[]
}

export interface RoleMembersAddResult {
  added_count: number
}

export interface RoleMembersRemoveResult {
  removed_count: number
}

export const roleApi = {
  getList(params: RoleQuery = {}) {
    return http.get<PaginatedResponse<RoleItem>>('/role/list', { params })
  },
  create(data: RoleCreatePayload) {
    return http.post<ApiResponse<null>>('/role/create', data)
  },
  update(data: RoleUpdatePayload) {
    return http.post<ApiResponse<null>>('/role/update', data)
  },
  delete(params: { role_id: number }) {
    return http.delete<ApiResponse<null>>('/role/delete', { params })
  },
  getAuthorized(params: { id: number }) {
    return http.get<ApiResponse<RoleAuthorizedData>>('/role/authorized', { params })
  },
  updateAuthorized(data: RoleAuthorizePayload) {
    return http.post<ApiResponse<null>>('/role/authorized', data)
  },
  updateDataScope(data: RoleDataScopePayload) {
    return http.post<ApiResponse<RoleItem>>('/role/data_scope', data)
  },
  getMembers(params: RoleMembersQuery) {
    return http.get<PaginatedResponse<RoleMemberItem>>('/role/members', { params })
  },
  addMembers(data: RoleMembersActionPayload) {
    return http.post<ApiResponse<RoleMembersAddResult>>('/role/members/add', data)
  },
  removeMembers(data: RoleMembersActionPayload) {
    return http.post<ApiResponse<RoleMembersRemoveResult>>('/role/members/remove', data)
  },
}
