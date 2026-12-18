import { http } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'
import { getToken } from '@/utils/auth'

export interface PostItem {
  id: number
  code: string
  name: string
  sort: number
  status: number
  remark?: string | null
  created_at?: string
  updated_at?: string
}

export interface PostQuery extends PageQuery {
  code?: string
  name?: string
  status?: number
}

export interface PostCreatePayload {
  code: string
  name: string
  sort?: number
  status?: number
  remark?: string | null
}

export interface PostUpdatePayload {
  id: number
  code?: string
  name?: string
  sort?: number
  status?: number
  remark?: string | null
}

/**
 * 发起带认证头的二进制流请求，用于 CSV 导出与导入模板下载
 */
export async function fetchAuthorizedBlob(
  path: string,
  params: Record<string, string | number | boolean | null | undefined> = {},
): Promise<Blob> {
  const baseApi = (import.meta.env.VITE_BASE_API || '/api/v1').replace(/\/$/, '')
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  }
  const query = search.toString()
  const url = query ? `${baseApi}${normalizedPath}?${query}` : `${baseApi}${normalizedPath}`
  const token = getToken()
  const response = await fetch(url, {
    headers: token ? { token } : {},
  })
  if (!response.ok) {
    let errorMsg = `HTTP ${response.status}`
    try {
      const errJson = (await response.json()) as { detail?: string; msg?: string }
      errorMsg = errJson.detail || errJson.msg || errorMsg
    } catch {
      // 响应体非 JSON 时保留 HTTP 状态描述
    }
    throw new Error(errorMsg)
  }
  return response.blob()
}

/**
 * 触发浏览器下载 Blob 文件并释放临时 ObjectURL
 */
export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

export const postApi = {
  getList(params: PostQuery = {}) {
    return http.get<PaginatedResponse<PostItem>>('/post/list', { params })
  },
  getAll() {
    return http.get<ApiResponse<PostItem[]>>('/post/all')
  },
  getById(params: { id: number }) {
    return http.get<ApiResponse<PostItem>>('/post/get', { params })
  },
  create(data: PostCreatePayload) {
    return http.post<ApiResponse<null>>('/post/create', data)
  },
  update(data: PostUpdatePayload) {
    return http.post<ApiResponse<null>>('/post/update', data)
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/post/delete', { params })
  },
  exportCsv(params: Omit<PostQuery, 'page' | 'page_size'> = {}) {
    return fetchAuthorizedBlob('/post/export', params)
  },
}
