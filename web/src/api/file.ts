import axios, { AxiosError } from 'axios'
import { http, reqReject, reqResolve, resolveResError } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'
import { feedback } from '@/utils/feedback'

export interface FileItem {
  id: number
  name: string
  storage_path: string
  url: string
  mime_type: string
  size: number
  sha256: string
  storage: string
  is_public: boolean
  biz_type: string | null
  biz_id: number | null
  created_by: number | null
  created_at: string | null
}

export interface FileQuery extends PageQuery {
  name?: string
  mime_type?: string
  is_public?: boolean
  created_by?: number
  biz_type?: string
}

const blobClient = axios.create({
  baseURL: import.meta.env.VITE_BASE_API || '/api/v1',
  timeout: 60000,
})

blobClient.interceptors.request.use(reqResolve, reqReject)

/**
 * 携带鉴权令牌请求二进制 Blob 资源，并将 JSON 错误体解析后通过 feedback 抛出。
 */
export async function fetchAuthBlob(url: string, params?: object): Promise<Blob> {
  try {
    const response = await blobClient.get<Blob>(url, {
      params,
      responseType: 'blob',
    })
    return response.data
  } catch (error) {
    const axiosErr = error as AxiosError<Blob>
    const status = axiosErr.response?.status
    const errBlob = axiosErr.response?.data
    let detail: string | undefined
    if (errBlob instanceof Blob && errBlob.type.includes('application/json')) {
      const text = await errBlob.text()
      const parsed = JSON.parse(text) as { msg?: string; detail?: string }
      detail = parsed.msg ?? parsed.detail
    }
    const message = resolveResError(status, detail ?? axiosErr.message)
    feedback.message.error(message)
    throw error
  }
}

/**
 * 触发浏览器下载 Blob 文件并释放临时 ObjectURL。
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

export const fileApi = {
  getList(params: FileQuery = {}) {
    return http.get<PaginatedResponse<FileItem>>('/file/list', { params })
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/file/delete', { params })
  },
  downloadBlob(fileId: number) {
    return fetchAuthBlob(`/file/download/${fileId}`)
  },
}
