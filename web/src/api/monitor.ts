import { http } from './request'
import type { ApiResponse } from '@/types/api'

export interface CpuMetrics {
  cores: number
  load_avg: number[] | null
  arch: string
}

export interface MemoryMetrics {
  total_bytes: number
  used_bytes: number
  available_bytes: number
  usage_percent: number
}

export interface DiskUsageItem {
  label: string
  path: string
  total_bytes: number
  used_bytes: number
  free_bytes: number
  usage_percent: number
}

export interface RuntimeMetrics {
  python_version: string
  platform: string
  system: string
  pid: number
}

export interface DbPoolStatus {
  pool_type: string
  size?: number
  checkedin?: number
  checkedout?: number
  overflow?: number
}

export interface DatabaseMetrics {
  name: string
  version: string
  size_bytes: number
  pool: DbPoolStatus
}

export interface AppMetrics {
  name: string
  version: string
  started_at: string
  uptime_seconds: number
}

export interface ServerMonitorInfo {
  cpu: CpuMetrics
  memory: MemoryMetrics
  disks: DiskUsageItem[]
  runtime: RuntimeMetrics
  database: DatabaseMetrics
  app: AppMetrics
}

export interface LoginTrendPoint {
  date: string
  success_count: number
  fail_count: number
  total_count: number
}

export interface LatestBackupInfo {
  id: number
  filename: string
  file_size: number
  status: number
  backup_type: string
  trigger_type: string
  error_msg?: string | null
  created_at: string
}

export interface RecentOperateLogItem {
  id: number
  trace_id: string
  user_id: number | null
  username: string
  type: string
  sub_type: number
  biz_id: string | null
  action: string
  success: boolean
  request_method: string
  request_url: string
  user_ip: string
  created_at: string
}

export interface DashboardSummary {
  active_user_count: number
  total_user_count: number
  online_session_count: number
  today_login_count: number
  unprocessed_error_count: number
  unread_notify_count: number
  latest_backup: LatestBackupInfo | null
  login_trend_7d: LoginTrendPoint[]
  recent_operate_logs: RecentOperateLogItem[]
}

export const monitorApi = {
  getServer() {
    return http.get<ApiResponse<ServerMonitorInfo>>('/monitor/server')
  },
  getDashboard() {
    return http.get<ApiResponse<DashboardSummary>>('/monitor/dashboard')
  },
}
