export interface LoginPayload {
  username: string
  password: string
  captcha_id?: string
  captcha_code?: string
}

export interface LoginResult {
  access_token: string
  refresh_token: string
  username: string
}

export interface RefreshTokenPayload {
  refresh_token: string
}

export interface RefreshTokenResult {
  access_token: string
}

export interface RoleBrief {
  id: number
  name: string
  code?: string | null
  desc?: string
}

export interface UserInfo {
  id: number
  username: string
  alias?: string | null
  nickname?: string | null
  email: string
  phone?: string | null
  sex?: number
  avatar: string
  avatar_file_id?: number | null
  roles: RoleBrief[]
  is_superuser: boolean
  status: number
  /** @deprecated 兼容未迁移视图，优先使用 status === 0 */
  is_active?: boolean
  must_change_password?: boolean
  expire_at?: string | null
  preferences?: Record<string, unknown> | null
  remark?: string | null
  dept_id?: number | null
  last_login?: string | null
}

export interface UpdatePasswordPayload {
  old_password: string
  new_password: string
}
