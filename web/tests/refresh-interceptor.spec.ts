import axios, { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mockState = vi.hoisted(() => ({
  accessToken: '',
  refreshToken: '',
  logoutCalls: 0,
  toastMessages: [] as string[],
}))

vi.mock('@/utils/auth', () => ({
  getToken: () => mockState.accessToken,
  setToken: (token: string) => {
    mockState.accessToken = token
  },
  getRefreshToken: () => mockState.refreshToken,
  setRefreshToken: (token: string) => {
    mockState.refreshToken = token
  },
  clearAuthTokens: () => {
    mockState.accessToken = ''
    mockState.refreshToken = ''
  },
}))

vi.mock('@/utils/feedback', () => ({
  feedback: {
    message: {
      error: (msg: string) => {
        mockState.toastMessages.push(msg)
      },
      success: vi.fn(),
      warning: vi.fn(),
      info: vi.fn(),
    },
    confirm: vi.fn(),
    progress: {
      start: vi.fn(),
      done: vi.fn(),
    },
  },
}))

import { attachInterceptors, registerUnauthorizedHandler } from '@/api/request'

interface MockResponse {
  status: number
  data: { code: number; msg: string; data: unknown }
}

function createMockClient(handler: (config: InternalAxiosRequestConfig) => Promise<MockResponse>) {
  const adapter: AxiosAdapter = async (config) => {
    const result = await handler(config)
    if (result.status >= 400) {
      throw new AxiosError(
        result.data.msg || 'Request failed',
        'ERR_BAD_REQUEST',
        config,
        {},
        {
          status: result.status,
          statusText: String(result.status),
          headers: {},
          config,
          data: result.data,
        },
      )
    }
    return {
      status: result.status,
      statusText: 'OK',
      headers: {},
      config,
      data: result.data,
    }
  }

  return attachInterceptors(axios.create({ adapter }))
}

describe('Axios 401 无感刷新拦截器', () => {
  beforeEach(() => {
    mockState.accessToken = ''
    mockState.refreshToken = ''
    mockState.logoutCalls = 0
    mockState.toastMessages = []
    registerUnauthorizedHandler(() => {
      mockState.logoutCalls += 1
      mockState.accessToken = ''
      mockState.refreshToken = ''
    })
  })

  it('access_token 过期且有合法 refresh_token 时：自动刷新并无感重放原请求', async () => {
    mockState.accessToken = 'expired-access-token'
    mockState.refreshToken = 'valid-refresh-token'

    let refreshCount = 0
    let userinfoCalls = 0

    const client = createMockClient(async (config) => {
      if (config.url === '/base/refresh_token') {
        refreshCount += 1
        const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data
        expect(body.refresh_token).toBe('valid-refresh-token')
        return {
          status: 200,
          data: { code: 200, msg: 'OK', data: { access_token: 'fresh-access-token' } },
        }
      }
      if (config.url === '/base/userinfo') {
        userinfoCalls += 1
        if (config.headers.token === 'expired-access-token') {
          return { status: 401, data: { code: 401, msg: '登录已过期', data: null } }
        }
        if (config.headers.token === 'fresh-access-token') {
          return { status: 200, data: { code: 200, msg: 'OK', data: { username: 'admin' } } }
        }
      }
      throw new Error(`Unexpected request: ${config.url}`)
    })

    const res = (await client.get('/base/userinfo')) as unknown as { data: { username: string } }
    expect(res.data.username).toBe('admin')
    expect(refreshCount).toBe(1)
    expect(userinfoCalls).toBe(2)
    expect(mockState.accessToken).toBe('fresh-access-token')
    expect(mockState.logoutCalls).toBe(0)
    expect(mockState.toastMessages).toHaveLength(0)
  })

  it('多个并发请求同时 401 时：单飞锁保证只刷新一次，且全部请求用新 token 重放成功', async () => {
    mockState.accessToken = 'expired-access-token'
    mockState.refreshToken = 'valid-refresh-token'

    let refreshCount = 0
    const client = createMockClient(async (config) => {
      if (config.url === '/base/refresh_token') {
        refreshCount += 1
        await new Promise((resolve) => setTimeout(resolve, 20))
        return {
          status: 200,
          data: { code: 200, msg: 'OK', data: { access_token: 'fresh-concurrent-token' } },
        }
      }
      if (config.headers.token === 'expired-access-token') {
        return { status: 401, data: { code: 401, msg: '登录已过期', data: null } }
      }
      if (config.headers.token === 'fresh-concurrent-token') {
        return { status: 200, data: { code: 200, msg: 'OK', data: { path: config.url } } }
      }
      return { status: 401, data: { code: 401, msg: '未认证', data: null } }
    })

    const [r1, r2, r3] = (await Promise.all([
      client.get('/base/userinfo'),
      client.get('/base/usermenu'),
      client.get('/base/userapi'),
    ])) as unknown as Array<{ data: { path: string } }>

    expect(refreshCount).toBe(1)
    expect(r1?.data.path).toBe('/base/userinfo')
    expect(r2?.data.path).toBe('/base/usermenu')
    expect(r3?.data.path).toBe('/base/userapi')
    expect(mockState.logoutCalls).toBe(0)
    expect(mockState.toastMessages).toHaveLength(0)
  })

  it('没有 refresh_token 时：不请求刷新接口，直接清理状态并跳转登录', async () => {
    mockState.accessToken = 'expired-access-token'
    mockState.refreshToken = ''

    let refreshCount = 0
    const client = createMockClient(async (config) => {
      if (config.url === '/base/refresh_token') {
        refreshCount += 1
      }
      return { status: 401, data: { code: 401, msg: '登录已过期', data: null } }
    })

    await expect(client.get('/base/userinfo')).rejects.toMatchObject({ code: 401 })
    expect(refreshCount).toBe(0)
    expect(mockState.logoutCalls).toBe(1)
    expect(mockState.accessToken).toBe('')
    expect(mockState.toastMessages).toEqual(['登录已过期'])
  })

  it('refresh_token 自身过期返回 401 时：不进入死循环，并发请求仅触发一次登出与弹窗', async () => {
    mockState.accessToken = 'expired-access-token'
    mockState.refreshToken = 'expired-refresh-token'

    let refreshCount = 0
    const client = createMockClient(async (config) => {
      if (config.url === '/base/refresh_token') {
        refreshCount += 1
        await new Promise((resolve) => setTimeout(resolve, 10))
        return { status: 401, data: { code: 401, msg: '登录已过期', data: null } }
      }
      return { status: 401, data: { code: 401, msg: '登录已过期', data: null } }
    })

    const results = await Promise.allSettled([
      client.get('/base/userinfo'),
      client.get('/base/usermenu'),
    ])

    expect(results[0].status).toBe('rejected')
    expect(results[1].status).toBe('rejected')
    expect(refreshCount).toBe(1)
    expect(mockState.logoutCalls).toBe(1)
    expect(mockState.refreshToken).toBe('')
    expect(mockState.toastMessages).toEqual(['登录已过期'])
  })
})
