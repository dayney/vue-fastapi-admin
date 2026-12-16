interface StoredEntry<T> {
  value: T
  time: number
  expire: number | null
}

const DEFAULT_EXPIRE_MS = 60 * 60 * 24 * 7 * 1000

function normalizeKey(key: string): string {
  return key.toUpperCase()
}

function getStorageArea(): Storage | null {
  if (typeof window === 'undefined' || !window.localStorage) {
    return null
  }
  return window.localStorage
}

export const lStorage = {
  set<T>(key: string, value: T, expireMs: number | null = DEFAULT_EXPIRE_MS): void {
    const area = getStorageArea()
    if (!area) return
    const payload: StoredEntry<T> = {
      value,
      time: Date.now(),
      expire: expireMs !== null ? Date.now() + expireMs : null,
    }
    area.setItem(normalizeKey(key), JSON.stringify(payload))
  },

  get<T>(key: string): T | null {
    const area = getStorageArea()
    if (!area) return null
    const storageKey = normalizeKey(key)
    const raw = area.getItem(storageKey)
    if (!raw) return null

    try {
      const parsed = JSON.parse(raw) as StoredEntry<T>
      if (parsed && typeof parsed === 'object' && 'value' in parsed) {
        if (parsed.expire === null || parsed.expire >= Date.now()) {
          return parsed.value
        }
        area.removeItem(storageKey)
        return null
      }
      return parsed as unknown as T
    } catch {
      area.removeItem(storageKey)
      return null
    }
  },

  remove(key: string): void {
    getStorageArea()?.removeItem(normalizeKey(key))
  },
}

/**
 * 清理旧版前端遗留的不安全明文登录缓存与主题色缓存
 */
export function cleanupLegacyStorage(): void {
  lStorage.remove('loginInfo')
  if (typeof window !== 'undefined' && window.localStorage) {
    window.localStorage.removeItem('__THEME_COLOR__')
  }
}
