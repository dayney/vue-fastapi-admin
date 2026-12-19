export type CommonStatusValue = 0 | 1

export type DataScopeValue = 1 | 2 | 3 | 4 | 5

export type UserSexValue = 0 | 1 | 2

export type DictColorType = 'primary' | 'success' | 'warning' | 'danger' | 'info'

export interface DictItem {
  id?: number
  dict_type?: string
  label: string
  value: string
  sort?: number
  status?: number
  color_type?: string | null
  css_class?: string | null
  label_i18n?: Record<string, string> | null
  is_default?: boolean
  remark?: string | null
}

export type DictMap = Record<string, DictItem[]>

export type PublicSiteConfigRaw = Record<string, string | boolean | number | null | undefined>

export interface SiteConfigState {
  name: string
  shortName: string
  slogan: string
  description: string
  copyright: string
  logo: string
  logoDark: string
  favicon: string
  loginBg: string
  icpNumber: string
  policeNumber: string
  userAgreement: string
  privacyPolicy: string
  loginWelcome: string
  supportContact: string
  watermarkTemplate: string
  defaultLocale: string
  defaultDark: boolean
  watermarkEnabled: boolean
  maintenanceMode: boolean
  announcementBanner: string
  captchaEnabled: boolean
}

export interface FileRecordItem {
  id: number
  name: string
  storage_path?: string
  url: string
  mime_type: string
  size: number
  sha256?: string
  storage?: string
  is_public: boolean
  biz_type?: string | null
  biz_id?: number | null
  created_at?: string
  created_by?: number | null
}

export interface ImportErrorItem {
  row: number
  message: string
}

export interface ImportResult {
  total: number
  success_count: number
  fail_count: number
  errors: ImportErrorItem[]
}
