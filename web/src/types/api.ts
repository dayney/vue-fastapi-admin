export interface ApiResponse<T = unknown> {
  code: number
  msg: string
  data: T
}

export interface PaginatedResponse<T> extends ApiResponse<T[]> {
  total: number
  page: number
  page_size: number
}

export interface PageQuery {
  page?: number
  page_size?: number
}

export interface ApiErrorPayload {
  code: number | string | undefined
  message: string
  error: unknown
}

export interface RequestConfigExtra {
  noNeedToken?: boolean
  _isRefreshRequest?: boolean
  _retry?: boolean
}
