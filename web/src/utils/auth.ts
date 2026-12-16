import { lStorage } from './storage'

export const ACCESS_TOKEN_KEY = 'access_token'
export const REFRESH_TOKEN_KEY = 'refresh_token'

const TOKEN_EXPIRE_MS = 60 * 60 * 6 * 1000
const REFRESH_EXPIRE_MS = 60 * 60 * 24 * 7 * 1000

export function getToken(): string | null {
  return lStorage.get<string>(ACCESS_TOKEN_KEY)
}

export function setToken(token: string): void {
  lStorage.set(ACCESS_TOKEN_KEY, token, TOKEN_EXPIRE_MS)
}

export function getRefreshToken(): string | null {
  return lStorage.get<string>(REFRESH_TOKEN_KEY)
}

export function setRefreshToken(token: string): void {
  lStorage.set(REFRESH_TOKEN_KEY, token, REFRESH_EXPIRE_MS)
}

export function clearAuthTokens(): void {
  lStorage.remove(ACCESS_TOKEN_KEY)
  lStorage.remove(REFRESH_TOKEN_KEY)
}
