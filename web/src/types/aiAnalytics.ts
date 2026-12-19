import type { PageQuery } from './api'

export type AnalyticsGranularity = 'day' | 'week' | 'month'
export type AnalyticsMetric = 'cost' | 'calls' | 'tokens'
export type AnalyticsSortBy = 'cost' | 'calls' | 'tokens'
export type AnalyticsCurrency = 'CNY' | 'USD'

export interface AnalyticsBaseQuery {
  start_date?: string
  end_date?: string
  dept_id?: number
  include_children?: boolean
  model_code?: string
  currency?: AnalyticsCurrency
}

export interface AnalyticsTrendQuery extends AnalyticsBaseQuery {
  granularity?: AnalyticsGranularity
  metric?: AnalyticsMetric
}

export interface AnalyticsDeptQuery extends AnalyticsBaseQuery {
  parent_dept_id?: number
  sort_by?: AnalyticsSortBy
}

export interface AnalyticsUserQuery extends AnalyticsBaseQuery, PageQuery {
  keyword?: string
  sort_by?: AnalyticsSortBy
}

export interface AnalyticsExportQuery extends AnalyticsBaseQuery {
  parent_dept_id?: number
  keyword?: string
  sort_by?: AnalyticsSortBy
}

export interface AnalyticsPeriodMeta {
  start_date: string
  end_date: string
  mom_start_date: string
  mom_end_date: string
  yoy_start_date: string
  yoy_end_date: string
  currency: AnalyticsCurrency
  usd_to_cny_rate: number
  is_full_month: boolean
}

export interface AnalyticsMetricCard {
  current: number
  mom_prev: number
  mom_rate: number | null
  mom_is_new: boolean
  yoy_prev: number
  yoy_rate: number | null
  yoy_is_new: boolean
  is_new: boolean
}

export interface AnalyticsDeptHighlight {
  dept_id: number | null
  dept_name: string
  value: number
  calls: number
  cost: number
  tokens: number
  mom_prev: number
  mom_rate: number | null
  mom_is_new: boolean
  yoy_prev: number
  yoy_rate: number | null
  yoy_is_new: boolean
  is_new: boolean
}

export interface AnalyticsOverviewOut {
  period: AnalyticsPeriodMeta
  total_cost: AnalyticsMetricCard
  total_calls: AnalyticsMetricCard
  total_tokens: AnalyticsMetricCard
  active_users: AnalyticsMetricCard
  top_cost_dept: AnalyticsDeptHighlight | null
  top_calls_dept: AnalyticsDeptHighlight | null
}

export interface AnalyticsTrendPoint {
  label: string
  date: string
  current: number
  mom: number
  yoy: number
  mom_rate: number | null
  mom_is_new: boolean
  yoy_rate: number | null
  yoy_is_new: boolean
}

export interface AnalyticsTrendOut {
  period: AnalyticsPeriodMeta
  granularity: AnalyticsGranularity
  metric: AnalyticsMetric
  labels: string[]
  current_series: number[]
  mom_series: number[]
  yoy_series: number[]
  points: AnalyticsTrendPoint[]
}

export interface DeptRankItem {
  dept_id: number | null
  dept_name: string
  parent_id: number | null
  is_direct: boolean
  has_children: boolean
  calls: number
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  cost: number
  share_rate: number
  mom_prev: number
  mom_rate: number | null
  mom_is_new: boolean
  yoy_prev: number
  yoy_rate: number | null
  yoy_is_new: boolean
  is_new: boolean
}

export interface DeptRankOut {
  period: AnalyticsPeriodMeta
  parent_dept_id: number | null
  include_children: boolean
  sort_by: AnalyticsSortBy
  items: DeptRankItem[]
}

export interface UserRankItem {
  user_id: number
  username: string
  dept_id: number | null
  dept_name: string
  calls: number
  conversation_turns: number
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  cost: number
  mom_prev: number
  mom_rate: number | null
  mom_is_new: boolean
  yoy_prev: number
  yoy_rate: number | null
  yoy_is_new: boolean
  is_new: boolean
  top_model_code: string
  top_model_name: string
}

export interface ModelShareItem {
  model_code: string
  model_name: string
  provider_type: string
  is_local: boolean
  calls: number
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  cost: number
  cost_share_rate: number
  calls_share_rate: number
  tokens_share_rate: number
}

export interface ModelShareOut {
  period: AnalyticsPeriodMeta
  total_cost: number
  total_calls: number
  total_tokens: number
  paid_cost: number
  paid_calls: number
  local_calls: number
  items: ModelShareItem[]
}
