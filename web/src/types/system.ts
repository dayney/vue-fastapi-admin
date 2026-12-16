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
  email: string
  is_active: boolean
  is_superuser: boolean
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
  dept_id?: number | null
}

export interface UserCreatePayload {
  username: string
  email: string
  password: string
  is_active: boolean
  is_superuser: boolean
  role_ids: number[]
  dept_id?: number | null
}

export interface UserUpdatePayload {
  id: number
  username: string
  email: string
  is_active: boolean
  is_superuser: boolean
  role_ids: number[]
  dept_id?: number | null
}

export interface RoleItem {
  id: number
  name: string
  desc: string
  created_at?: string
  updated_at?: string
}

export interface RoleQuery extends PageQuery {
  role_name?: string
}

export interface RoleCreatePayload {
  name: string
  desc: string
}

export interface RoleUpdatePayload {
  id: number
  name: string
  desc: string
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
  order: number
  parent_id: number
  is_active: boolean
  is_hidden: boolean
  component: string
  keepalive: boolean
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
  order: number
  parent_id: number
  is_active: boolean
  is_hidden?: boolean
  component?: string
  keepalive?: boolean
  redirect?: string | null
}

export interface MenuUpdatePayload {
  id: number
  menu_type?: MenuType
  name?: string
  perms?: string | null
  icon?: string | null
  path?: string
  order?: number
  parent_id?: number
  is_active?: boolean
  is_hidden?: boolean
  component?: string
  keepalive?: boolean
  redirect?: string | null
}

export interface ApiItem {
  id: number
  path: string
  summary: string
  method: HttpMethod
  tags: string
  created_at?: string
  updated_at?: string
}

export interface ApiQuery extends PageQuery {
  path?: string
  summary?: string
  tags?: string
}

export interface ApiCreatePayload {
  path: string
  summary: string
  method: HttpMethod
  tags: string
}

export interface ApiUpdatePayload extends ApiCreatePayload {
  id: number
}

export interface DeptItem {
  id: number
  name: string
  desc: string
  order: number
  parent_id: number
  children?: DeptItem[]
}

export interface DeptQuery {
  name?: string
}

export interface DeptCreatePayload {
  name: string
  desc: string
  order: number
  parent_id: number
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
  status?: number | string | null
  start_time?: string
  end_time?: string
}
