import { http, resolveResError } from './request'
import type { ApiResponse, PageQuery, PaginatedResponse } from '@/types/api'
import { getToken } from '@/utils/auth'

export type BackupTriggerType = 'manual' | 'schedule'

export interface BackupItem {
  id: number
  filename: string
  file_path: string
  file_size: number
  include_uploads: boolean
  trigger_type: BackupTriggerType | string
  status: number
  duration_ms: number
  error_msg: string | null
  created_by: number | null
  created_at: string
}

export interface BackupQuery extends PageQuery {
  status?: number
  trigger_type?: string
  filename?: string
}

export interface BackupCreatePayload {
  include_uploads: boolean
}

export interface BackupRestoreGuide {
  backup_id: number
  filename: string
  include_uploads: boolean
  host: string
  port: number
  username: string
  database: string
  commands: string[]
  restore_to_new_db_command: string
  warning: string
}

function parseContentDispositionFilename(header: string | null, fallback: string): string {
  if (!header) return fallback
  const utf8Match = /filename\*=UTF-8''([^;\n]+)/i.exec(header)
  if (utf8Match?.[1]) {
    return decodeURIComponent(utf8Match[1].trim())
  }
  const plainMatch = /filename="?([^";\n]+)"?/i.exec(header)
  if (plainMatch?.[1]) {
    return plainMatch[1].trim()
  }
  return fallback
}

export const backupApi = {
  getList(params: BackupQuery = {}) {
    return http.get<PaginatedResponse<BackupItem>>('/backup/list', { params })
  },
  create(data: BackupCreatePayload) {
    return http.post<ApiResponse<BackupItem>>('/backup/create', data, { timeout: 120000 })
  },
  delete(params: { id: number }) {
    return http.delete<ApiResponse<null>>('/backup/delete', { params })
  },
  getRestoreGuide(backupId: number) {
    return http.get<ApiResponse<BackupRestoreGuide>>(`/backup/restore_guide/${backupId}`)
  },
  async download(
    backupId: number,
    confirmPassword: string,
    fallbackFilename: string,
  ): Promise<{ blob: Blob; filename: string }> {
    const baseApi = (import.meta.env.VITE_BASE_API || '/api/v1').replace(/\/$/, '')
    const token = getToken()
    const headers: Record<string, string> = {
      'X-Confirm-Password': confirmPassword,
    }
    if (token) {
      headers.token = token
    }

    const response = await fetch(`${baseApi}/backup/download/${backupId}`, {
      method: 'GET',
      headers,
    })

    if (!response.ok) {
      let detailMsg: string | undefined
      try {
        const errPayload = (await response.json()) as { msg?: string; detail?: string }
        detailMsg = errPayload.msg || errPayload.detail
      } catch {
        detailMsg = undefined
      }
      throw new Error(resolveResError(response.status, detailMsg))
    }

    const blob = await response.blob()
    const filename = parseContentDispositionFilename(
      response.headers.get('content-disposition'),
      fallbackFilename,
    )
    return { blob, filename }
  },
}
