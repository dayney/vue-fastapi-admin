import type { PageQuery } from './api'
import type { RoleBrief } from './auth'

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH'
export type MenuType = 'catalog' | 'menu' | 'button' | 'tab'

export interface DeptBrief {
  id: number
  name: string
}

export interface UserItem {
  id: number
  username: string
  alias?: string | null
  nickname?: string | null
  email: string
  phone?: string | null
  sex: number
  avatar_file_id?: number | null
  status: number
  is_superuser: boolean
  must_change_password?: boolean
  expire_at?: string | null
  remark?: string | null
  last_login: string | null
  created_at?: string
  updated_at?: string
  roles: RoleBrief[]
  dept?: DeptBrief | null
  dept_id?: number | null
}

export interface UserQuery extends PageQuery {
  username?: string
  email?: string
  phone?: string
  status?: number
  dept_id?: number | null
}

export interface UserCreatePayload {
  username: string
  email: string
  password: string
  alias?: string | null
  nickname?: string | null
  phone?: string | null
  sex?: number
  status: number
  is_superuser: boolean
  role_ids: number[]
  post_ids?: number[]
  dept_id?: number | null
  expire_at?: string | null
  remark?: string | null
}

export interface UserUpdatePayload {
  id: number
  username?: string
  email?: string
  alias?: string | null
  nickname?: string | null
  phone?: string | null
  sex?: number
  avatar_file_id?: number | null
  status?: number
  /** @deprecated 兼容未迁移视图 (profile)，优先使用 status */
  is_active?: boolean
  is_superuser?: boolean
  role_ids?: number[]
  post_ids?: number[]
  dept_id?: number | null
  expire_at?: string | null
  remark?: string | null
}

export interface ResetPasswordPayload {
  user_id: number
  new_password?: string
}

export interface ResetPasswordResult {
  new_password: string
}

export interface RoleItem {
  id: number
  name: string
  code?: string | null
  desc: string
  sort: number
  status: number
  data_scope: number
  data_scope_dept_ids?: number[] | null
  is_builtin: boolean
  remark?: string | null
  created_at?: string
  updated_at?: string
}

export interface RoleQuery extends PageQuery {
  role_name?: string
  code?: string
  status?: number
}

export interface RoleCreatePayload {
  name: string
  code?: string | null
  desc: string
  sort?: number
  status?: number
  data_scope?: number
  data_scope_dept_ids?: number[] | null
  remark?: string | null
}

export interface RoleUpdatePayload {
  id: number
  name?: string
  code?: string | null
  desc?: string
  sort?: number
  status?: number
  data_scope?: number
  data_scope_dept_ids?: number[] | null
  remark?: string | null
}

export interface ApiInfoBrief {
  path: string
  method: string
}

export interface RoleAuthorizedData extends RoleItem {
  menus: MenuItem[]
  apis: ApiItem[]
  users: UserItem[]
}

export interface RoleAuthorizePayload {
  id: number
  menu_ids: number[]
  api_infos: ApiInfoBrief[]
}

export interface MenuItem {
  id: number
  name: string
  path: string
  menu_type: MenuType
  perms?: string | null
  icon?: string | null
  sort: number
  parent_id: number
  status: number
  /** @deprecated 兼容未迁移视图 (role/authorize)，后端已统一返回 status */
  is_active?: boolean
  is_hidden: boolean
  component: string
  component_name?: string | null
  keepalive: boolean
  always_show?: boolean
  is_builtin?: boolean
  redirect?: string | null
  created_at?: string
  button_count?: number
  tab_count?: number
  children?: MenuItem[]
}

export interface MenuQuery extends PageQuery {
  include_controls?: boolean
}

export interface MenuControlsData {
  buttons: MenuItem[]
  tabs: MenuItem[]
}

export interface MenuCreatePayload {
  menu_type: MenuType
  name: string
  perms?: string | null
  icon?: string | null
  path?: string
  sort: number
  parent_id: number
  status: number
  is_hidden?: boolean
  component?: string
  component_name?: string | null
  keepalive?: boolean
  always_show?: boolean
  redirect?: string | null
  api_ids?: number[]
}

export interface MenuUpdatePayload {
  id: number
  menu_type?: MenuType
  name?: string
  perms?: string | null
  icon?: string | null
  path?: string
  sort?: number
  parent_id?: number
  status?: number
  is_hidden?: boolean
  component?: string
  component_name?: string | null
  keepalive?: boolean
  always_show?: boolean
  redirect?: string | null
  api_ids?: number[]
}

export interface ApiItem {
  id: number
  path: string
  summary: string
  method: HttpMethod
  tags: string
  is_public: boolean
  created_at?: string
  updated_at?: string
}

export interface ApiQuery extends PageQuery {
  path?: string
  summary?: string
  tags?: string
  is_public?: boolean
}

export interface ApiCreatePayload {
  path: string
  summary: string
  method: HttpMethod
  tags: string
  is_public: boolean
}

export interface ApiUpdatePayload extends ApiCreatePayload {
  id: number
}

export interface DeptItem {
  id: number
  name: string
  desc: string
  sort: number
  parent_id: number
  leader_user_id?: number | null
  phone?: string | null
  email?: string | null
  status: number
  children?: DeptItem[]
}

export interface DeptQuery {
  name?: string
}

export interface DeptCreatePayload {
  name: string
  desc: string
  sort: number
  parent_id: number
  leader_user_id?: number | null
  phone?: string | null
  email?: string | null
  status?: number
}

export interface DeptUpdatePayload extends DeptCreatePayload {
  id: number
}

export interface AuditLogItem {
  id: number
  user_id?: number
  username: string
  module: string
  summary: string
  method: string
  path: string
  status: number
  response_time: number
  trace_id?: string
  user_ip?: string
  user_agent?: string
  request_args?: unknown
  response_body?: unknown
  created_at: string
}

export interface AuditLogQuery extends PageQuery {
  username?: string
  module?: string
  method?: string
  summary?: string
  path?: string
  trace_id?: string
  status?: number | string | null
  start_time?: string
  end_time?: string
}
