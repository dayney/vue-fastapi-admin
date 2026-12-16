import { getRefreshToken, getToken, setToken } from '../auth/token'
import { resolveResError } from './helpers'
import { useUserStore } from '@/store'

let refreshPromise = null

function logoutWithError(message) {
  const hasStoredToken = Boolean(getToken() || getRefreshToken())
  const userStore = useUserStore()
  userStore.logout()
  if (hasStoredToken) {
    window.$message?.error(message, { keepAliveOnHover: true })
  }
}

async function refreshAccessToken(service) {
  if (!refreshPromise) {
    const refreshToken = getRefreshToken()
    refreshPromise = service
      .post(
        '/base/refresh_token',
        { refresh_token: refreshToken },
        { noNeedToken: true, _isRefreshRequest: true }
      )
      .then((res) => {
        const newAccessToken = res.data.access_token
        setToken(newAccessToken)
        return newAccessToken
      })
      .catch((error) => {
        logoutWithError(error.message)
        throw error
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

export function reqResolve(config) {
  // 处理不需要token的请求
  if (config.noNeedToken) {
    return config
  }

  const token = getToken()
  if (token) {
    config.headers.token = config.headers.token || token
  }

  return config
}

export function reqReject(error) {
  return Promise.reject(error)
}

export function resResolve(response) {
  const { data, status, statusText } = response
  if (data?.code !== 200) {
    const code = data?.code ?? status
    /** 根据code处理对应的操作，并返回处理后的message */
    const message = resolveResError(code, data?.msg ?? statusText)
    window.$message?.error(message, { keepAliveOnHover: true })
    return Promise.reject({ code, message, error: data || response })
  }
  return Promise.resolve(data)
}

export async function resReject(error, service) {
  if (!error || !error.response) {
    const code = error?.code
    /** 根据code处理对应的操作，并返回处理后的message */
    const message = resolveResError(code, error.message)
    window.$message?.error(message)
    return Promise.reject({ code, message, error })
  }
  const { config, response } = error
  const { data, status } = response
  const code = data?.code ?? status
  const message = resolveResError(code, data?.msg ?? error.message)

  // 刷新接口自身失败直接抛给 refreshAccessToken 的 catch 统一登出，防止死循环
  if (config?._isRefreshRequest) {
    return Promise.reject({ code, message, error: data || response })
  }

  if (code === 401 && !config?._retry) {
    const refreshToken = getRefreshToken()
    if (!refreshToken) {
      logoutWithError(message)
      return Promise.reject({ code, message, error: data || response })
    }

    try {
      const newAccessToken = await refreshAccessToken(service)
      config._retry = true
      config.headers = config.headers || {}
      config.headers.token = newAccessToken
      return service(config)
    } catch (refreshError) {
      return Promise.reject(refreshError)
    }
  }

  if (code === 401) {
    logoutWithError(message)
    return Promise.reject({ code, message, error: data || response })
  }
  window.$message?.error(message, { keepAliveOnHover: true })
  return Promise.reject({ code, message, error: data || response })
}
