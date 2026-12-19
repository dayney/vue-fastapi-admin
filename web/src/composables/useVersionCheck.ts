import { onMounted, onUnmounted } from 'vue'
import { feedback } from '@/utils/feedback'

interface VersionManifest {
  version?: string
  buildTime?: string
}

const POLL_INTERVAL_MS = 5 * 60 * 1000

/**
 * 在生产环境中监听页面切回与定时轮询 `/version.json`，发现新版本时提示用户刷新。
 */
export function useVersionCheck(): void {
  if (!import.meta.env.PROD || typeof window === 'undefined' || typeof document === 'undefined') {
    return
  }

  let timerId: number | null = null
  let checking = false
  let notified = false

  function resolveVersionUrl(): string {
    const base = import.meta.env.BASE_URL || '/'
    const normalizedBase = base.endsWith('/') ? base : `${base}/`
    return `${normalizedBase}version.json?t=${Date.now()}`
  }

  function stopPolling(): void {
    if (timerId !== null) {
      window.clearInterval(timerId)
      timerId = null
    }
    document.removeEventListener('visibilitychange', handleVisibilityChange)
  }

  async function checkVersion(): Promise<void> {
    if (checking || notified) return
    checking = true
    try {
      const response = await fetch(resolveVersionUrl(), {
        method: 'GET',
        cache: 'no-store',
        headers: {
          'Cache-Control': 'no-cache',
        },
      })
      if (!response.ok) return
      const payload = (await response.json()) as VersionManifest
      const remoteVersion = typeof payload?.version === 'string' ? payload.version.trim() : ''
      if (!remoteVersion || remoteVersion === __APP_BUILD_VERSION__) {
        return
      }
      notified = true
      stopPolling()
      await feedback
        .confirm('检测到系统已发布新版本，刷新页面即可获取最新功能与修复，是否立即刷新？', '发现新版本', {
          confirmButtonText: '立即刷新',
          cancelButtonText: '稍后再说',
          type: 'info',
        })
        .then(() => {
          window.location.reload()
        })
        .catch(() => undefined)
    } catch {
      // 网络波动或离线时静默忽略，待下次切回页签或轮询重试
    } finally {
      checking = false
    }
  }

  function handleVisibilityChange(): void {
    if (document.visibilityState === 'visible') {
      void checkVersion()
    }
  }

  onMounted(() => {
    document.addEventListener('visibilitychange', handleVisibilityChange)
    timerId = window.setInterval(() => {
      void checkVersion()
    }, POLL_INTERVAL_MS)
  })

  onUnmounted(() => {
    stopPolling()
  })
}
