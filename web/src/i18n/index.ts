import { createI18n } from 'vue-i18n'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import en from 'element-plus/es/locale/lang/en'
import type { Language } from 'element-plus/es/locale'
import zhCNMessages from './locales/zh-CN.json'
import enUSMessages from './locales/en-US.json'
import { lStorage } from '@/utils/storage'

export type SupportedLocale = 'zh-CN' | 'en-US'

export const DEFAULT_LOCALE: SupportedLocale = 'zh-CN'

export const LOCALE_OPTIONS: ReadonlyArray<{ value: SupportedLocale; labelKey: string }> = [
  { value: 'zh-CN', labelKey: 'layout.switchLangChinese' },
  { value: 'en-US', labelKey: 'layout.switchLangEnglish' },
]

/**
 * 归一化并兼容迁移旧版本语言标识（'cn' -> 'zh-CN', 'en' -> 'en-US'）
 */
export function normalizeLocale(raw: unknown): SupportedLocale {
  if (raw === 'en' || raw === 'en-US') {
    return 'en-US'
  }
  if (raw === 'cn' || raw === 'zh-CN') {
    return 'zh-CN'
  }
  return DEFAULT_LOCALE
}

const storedLocale = lStorage.get<string>('locale')
const initialLocale = normalizeLocale(storedLocale)
if (storedLocale && storedLocale !== initialLocale) {
  lStorage.set('locale', initialLocale)
}

export const i18n = createI18n({
  legacy: false,
  locale: initialLocale,
  fallbackLocale: DEFAULT_LOCALE,
  messages: {
    'zh-CN': zhCNMessages,
    'en-US': enUSMessages,
  },
})

export function getElementLocale(locale: SupportedLocale): Language {
  return locale === 'en-US' ? en : zhCn
}

/**
 * 后端种子菜单与静态路径的国际化键映射表（未命中时直接展示后端原始名称）
 */
const MENU_TITLE_KEY_MAP: Record<string, string> = {
  '/workbench': 'routes.workbench',
  '/profile': 'routes.profile',
  '/system': 'routes.system',
  '/system/user': 'routes.user',
  user: 'routes.user',
  '/system/role': 'routes.role',
  role: 'routes.role',
  '/system/menu': 'routes.menu',
  menu: 'routes.menu',
  '/system/api': 'routes.api',
  api: 'routes.api',
  '/system/dept': 'routes.dept',
  dept: 'routes.dept',
  '/system/auditlog': 'routes.auditlog',
  auditlog: 'routes.auditlog',
  '/top-menu': 'routes.topMenu',
}

export function resolveRouteTitle(meta?: { titleKey?: string; title?: string }, path?: string): string {
  const { t } = i18n.global
  if (meta?.titleKey) {
    return t(meta.titleKey)
  }
  if (path && MENU_TITLE_KEY_MAP[path]) {
    return t(MENU_TITLE_KEY_MAP[path])
  }
  if (meta?.title) {
    return meta.title
  }
  return ''
}

export default i18n
