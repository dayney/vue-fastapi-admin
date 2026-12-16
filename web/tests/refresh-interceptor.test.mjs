import assert from 'node:assert/strict'
import { register } from 'node:module'
import { beforeEach, describe, it } from 'node:test'
import axios from 'axios'

// 在加载真实 interceptors.js 前，通过 Node ESM Loader Hook 注入内存态的 token 存储与 userStore
const mockState = {
  accessToken: '',
  refreshToken: '',
  logoutCalls: 0,
  toastMessages: [],
}

globalThis.__MOCK_AUTH_TEST_STATE__ = mockState
globalThis.window = {
  $message: {
    error(msg) {
      mockState.toastMessages.push(msg)
    },
  },
}

const loaderCode = `
export async function resolve(specifier, context, nextResolve) {
  if (specifier === '../auth/token') {
    return { shortCircuit: true, url: 'mock:auth-token' }
  }
  if (specifier === '@/store') {
    return { shortCircuit: true, url: 'mock:store' }
  }
  if (specifier === './helpers') {
    return nextResolve('./helpers.js', context)
  }
  return nextResolve(specifier, context)
}

export async function load(url, context, nextLoad) {
  if (url === 'mock:auth-token') {
    return {
      shortCircuit: true,
      format: 'module',
      source: \`
        const state = globalThis.__MOCK_AUTH_TEST_STATE__
        export const getToken = () => state.accessToken
        export const setToken = (t) => { state.accessToken = t }
        export const getRefreshToken = () => state.refreshToken
        export const setRefreshToken = (t) => { state.refreshToken = t }
        export const clearAuthTokens = () => {
          state.accessToken = ''
          state.refreshToken = ''
        }
      \`,
    }
  }
  if (url === 'mock:store') {
    return {
      shortCircuit: true,
      format: 'module',
      source: \`
        const state = globalThis.__MOCK_AUTH_TEST_STATE__
        export function useUserStore() {
          return {
            logout() {
              state.logoutCalls += 1
              state.accessToken = ''
              state.refreshToken = ''
            },
          }
        }
      \`,
    }
  }
  return nextLoad(url, context)
}
`

register(`data:text/javascript;base64,${Buffer.from(loaderCode).toString('base64')}`, import.meta.url)

const { reqResolve, reqReject, resResolve, resReject } = await import(
  '../src/utils/http/interceptors.js'
)

function createMockClient(handler) {
  const service = axios.create({
    adapter: async (config) => {
      const result = await handler(config)
      if (result.status >= 400) {
        const err = new axios.AxiosError(
          result.data?.msg || 'Request failed',
          'ERR_BAD_REQUEST',
          config,
          {},
          {
            status: result.status,
            statusText: String(result.status),
            headers: {},
            config,
            data: result.data,
          }
        )
        throw err
      }
      return {
        status: result.status,
        statusText: 'OK',
        headers: {},
        config,
        data: result.data,
      }
    },
  })
  service.interceptors.request.use(reqResolve, reqReject)
  service.interceptors.response.use(resResolve, (error) => resReject(error, service))
  return service
}

describe('Axios 401 无感刷新拦截器', () => {
  beforeEach(() => {
    mockState.accessToken = ''
    mockState.refreshToken = ''
    mockState.logoutCalls = 0
    mockState.toastMessages = []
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
        assert.equal(body.refresh_token, 'valid-refresh-token')
        return { status: 200, data: { code: 200, msg: 'OK', data: { access_token: 'fresh-access-token' } } }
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

    const res = await client.get('/base/userinfo')
    assert.equal(res.data.username, 'admin')
    assert.equal(refreshCount, 1)
    assert.equal(userinfoCalls, 2)
    assert.equal(mockState.accessToken, 'fresh-access-token')
    assert.equal(mockState.logoutCalls, 0)
    assert.equal(mockState.toastMessages.length, 0)
  })

  it('多个并发请求同时 401 时：单飞锁保证只刷新一次，且全部请求用新 token 重放成功', async () => {
    mockState.accessToken = 'expired-access-token'
    mockState.refreshToken = 'valid-refresh-token'

    let refreshCount = 0
    const client = createMockClient(async (config) => {
      if (config.url === '/base/refresh_token') {
        refreshCount += 1
        await new Promise((resolve) => setTimeout(resolve, 20))
        return { status: 200, data: { code: 200, msg: 'OK', data: { access_token: 'fresh-concurrent-token' } } }
      }
      if (config.headers.token === 'expired-access-token') {
        return { status: 401, data: { code: 401, msg: '登录已过期', data: null } }
      }
      if (config.headers.token === 'fresh-concurrent-token') {
        return { status: 200, data: { code: 200, msg: 'OK', data: { path: config.url } } }
      }
      return { status: 401, data: { code: 401, msg: '未认证', data: null } }
    })

    const [r1, r2, r3] = await Promise.all([
      client.get('/base/userinfo'),
      client.get('/base/usermenu'),
      client.get('/base/userapi'),
    ])

    assert.equal(refreshCount, 1)
    assert.equal(r1.data.path, '/base/userinfo')
    assert.equal(r2.data.path, '/base/usermenu')
    assert.equal(r3.data.path, '/base/userapi')
    assert.equal(mockState.logoutCalls, 0)
    assert.equal(mockState.toastMessages.length, 0)
  })

  it('没有 refresh_token 时：不请求刷新接口，直接清理状态并走重新登录', async () => {
    mockState.accessToken = 'expired-access-token'
    mockState.refreshToken = ''

    let refreshCount = 0
    const client = createMockClient(async (config) => {
      if (config.url === '/base/refresh_token') {
        refreshCount += 1
      }
      return { status: 401, data: { code: 401, msg: '登录已过期', data: null } }
    })

    await assert.rejects(() => client.get('/base/userinfo'), (err) => err.code === 401)
    assert.equal(refreshCount, 0)
    assert.equal(mockState.logoutCalls, 1)
    assert.equal(mockState.accessToken, '')
    assert.deepEqual(mockState.toastMessages, ['登录已过期'])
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

    assert.equal(results[0].status, 'rejected')
    assert.equal(results[1].status, 'rejected')
    assert.equal(refreshCount, 1)
    assert.equal(mockState.logoutCalls, 1)
    assert.equal(mockState.refreshToken, '')
    assert.deepEqual(mockState.toastMessages, ['登录已过期'])
  })
})
