export interface LoginPayload {
  username: string
  password: string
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
  desc?: string
}

export interface UserInfo {
  id: number
  username: string
  email: string
  avatar: string
  roles: RoleBrief[]
  is_superuser: boolean
  is_active: boolean
}

export interface UpdatePasswordPayload {
  old_password: string
  new_password: string
}
