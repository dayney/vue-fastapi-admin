import axios, {
  AxiosError,
  type AxiosInstance,
  type AxiosRequestConfig,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from 'axios'
import { i18n } from '@/i18n'
import type { ApiErrorPayload, ApiResponse } from '@/types/api'
import { getRefreshToken, getToken, setToken } from '@/utils/auth'
import { feedback } from '@/utils/feedback'

declare module 'axios' {
  export interface AxiosRequestConfig {
    noNeedToken?: boolean
    _isRefreshRequest?: boolean
    _retry?: boolean
  }
}

type UnauthorizedCallback = () => void | Promise<void>

let onUnauthorizedHandler: UnauthorizedCallback | null = null
let refreshPromise: Promise<string> | null = null

export function registerUnauthorizedHandler(handler: UnauthorizedCallback): void {
  onUnauthorizedHandler = handler
}

export function resolveResError(code: number | string | undefined, message?: string): string {
  const { t } = i18n.global
  if (message) {
    return message
  }
  switch (code) {
    case 400:
      return t('http.badRequest')
    case 401:
      return t('http.unauthorized')
    case 403:
      return t('http.forbidden')
    case 404:
      return t('http.notFound')
    case 500:
      return t('http.serverError')
    default:
      return code ? t('http.unknownError', { code: String(code) }) : t('http.networkError')
  }
}

function logoutWithError(message: string): void {
  const hasStoredToken = Boolean(getToken() || getRefreshToken())
  void onUnauthorizedHandler?.()
  if (hasStoredToken) {
    feedback.message.error(message)
  }
}

async function refreshAccessToken(service: AxiosInstance): Promise<string> {
  if (!refreshPromise) {
    const refreshToken = getRefreshToken()
    refreshPromise = service
      .post<never, ApiResponse<{ access_token: string }>>(
        '/base/refresh_token',
        { refresh_token: refreshToken },
        { noNeedToken: true, _isRefreshRequest: true },
      )
      .then((res) => {
        const newAccessToken = res.data.access_token
        setToken(newAccessToken)
        return newAccessToken
      })
      .catch((error: ApiErrorPayload) => {
        logoutWithError(error.message)
        throw error
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

export function reqResolve(config: InternalAxiosRequestConfig): InternalAxiosRequestConfig {
  if (config.noNeedToken) {
    return config
  }
  const token = getToken()
  if (token) {
    config.headers.token = config.headers.token || token
  }
  return config
}

export function reqReject(error: unknown): Promise<never> {
  return Promise.reject(error)
}

export function resResolve(response: AxiosResponse<ApiResponse>): ApiResponse | Promise<never> {
  const { data, status, statusText } = response
  if (data?.code !== 200) {
    const code = data?.code ?? status
    const message = resolveResError(code, data?.msg ?? statusText)
    feedback.message.error(message)
    const errPayload: ApiErrorPayload = { code, message, error: data || response }
    return Promise.reject(errPayload)
  }
  return data
}

export async function resReject(error: AxiosError<ApiResponse>, service: AxiosInstance): Promise<unknown> {
  if (!error || !error.response) {
    const code = error?.code
    const message = resolveResError(code, error?.message)
    feedback.message.error(message)
    return Promise.reject({ code, message, error } satisfies ApiErrorPayload)
  }

  const { config, response } = error
  const { data, status } = response
  const code = data?.code ?? status
  const message = resolveResError(code, data?.msg ?? error.message)

  // 刷新接口自身失败直接透传给 refreshAccessToken 的 catch 统一处理，防止死循环
  if (config?._isRefreshRequest) {
    return Promise.reject({ code, message, error: data || response } satisfies ApiErrorPayload)
  }

  if (code === 401 && config && !config._retry) {
    const refreshToken = getRefreshToken()
    if (!refreshToken) {
      logoutWithError(message)
      return Promise.reject({ code, message, error: data || response } satisfies ApiErrorPayload)
    }

    try {
      const newAccessToken = await refreshAccessToken(service)
      config._retry = true
      config.headers = config.headers ?? new axios.AxiosHeaders()
      config.headers.token = newAccessToken
      return service(config)
    } catch (refreshError) {
      return Promise.reject(refreshError)
    }
  }

  if (code === 401) {
    logoutWithError(message)
    return Promise.reject({ code, message, error: data || response } satisfies ApiErrorPayload)
  }

  feedback.message.error(message)
  return Promise.reject({ code, message, error: data || response } satisfies ApiErrorPayload)
}

export function attachInterceptors(service: AxiosInstance): AxiosInstance {
  service.interceptors.request.use(reqResolve, reqReject)
  service.interceptors.response.use(
    (response) => resResolve(response) as unknown as AxiosResponse,
    (error: AxiosError<ApiResponse>) => resReject(error, service),
  )
  return service
}

const axiosInstance = attachInterceptors(
  axios.create({
    baseURL: import.meta.env.VITE_BASE_API || '/api/v1',
    timeout: 12000,
  }),
)

export const http = {
  get<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
    return axiosInstance.get(url, config) as unknown as Promise<T>
  },
  post<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
    return axiosInstance.post(url, data, config) as unknown as Promise<T>
  },
  put<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
    return axiosInstance.put(url, data, config) as unknown as Promise<T>
  },
  delete<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
    return axiosInstance.delete(url, config) as unknown as Promise<T>
  },
}

export default axiosInstance
