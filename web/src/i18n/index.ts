import { createI18n } from 'vue-i18n'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import en from 'element-plus/es/locale/lang/en'
import type { Language } from 'element-plus/es/locale'
import zhCNMessages from './locales/zh-CN.json'
import enUSMessages from './locales/en-US.json'
import { lStorage } from '@/utils/storage'

export type SupportedLocale = 'zh-CN' | 'en-US'

export type LocaleMessageTree = Record<string, unknown>

interface LocaleModuleExport {
  default?: LocaleMessageTree
}

export const DEFAULT_LOCALE: SupportedLocale = 'zh-CN'

export const LOCALE_OPTIONS: ReadonlyArray<{ value: SupportedLocale; labelKey: string }> = [
  { value: 'zh-CN', labelKey: 'layout.switchLangChinese' },
  { value: 'en-US', labelKey: 'layout.switchLangEnglish' },
]

function isPlainObject(value: unknown): value is LocaleMessageTree {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function unwrapModuleExport(mod: LocaleModuleExport | LocaleMessageTree | undefined): LocaleMessageTree {
  if (!mod) return {}
  if ('default' in mod && isPlainObject(mod.default)) {
    return mod.default
  }
  return isPlainObject(mod) ? mod : {}
}

/**
 * 递归深度合并多语言消息树，同命名空间子模块可独立拆分而不互相覆盖
 */
export function deepMergeMessages(target: LocaleMessageTree, source: LocaleMessageTree): LocaleMessageTree {
  const result: LocaleMessageTree = { ...target }
  for (const [key, value] of Object.entries(source)) {
    const existing = result[key]
    if (isPlainObject(existing) && isPlainObject(value)) {
      result[key] = deepMergeMessages(existing, value)
    } else {
      result[key] = value
    }
  }
  return result
}

const zhCNModuleFiles = import.meta.glob<LocaleModuleExport>('./locales/modules/*.zh-CN.ts', {
  eager: true,
})
const enUSModuleFiles = import.meta.glob<LocaleModuleExport>('./locales/modules/*.en-US.ts', {
  eager: true,
})

export function buildLocaleMessages(
  base: LocaleMessageTree,
  moduleFiles: Record<string, LocaleModuleExport | LocaleMessageTree>,
): LocaleMessageTree {
  let merged: LocaleMessageTree = { ...base }
  for (const path of Object.keys(moduleFiles).sort()) {
    merged = deepMergeMessages(merged, unwrapModuleExport(moduleFiles[path]))
  }
  return merged
}

export function getLocaleModuleMaps(): {
  zhCN: Record<string, LocaleMessageTree>
  enUS: Record<string, LocaleMessageTree>
} {
  const normalizeModules = (
    rawMap: Record<string, LocaleModuleExport>,
    suffix: string,
  ): Record<string, LocaleMessageTree> => {
    const res: Record<string, LocaleMessageTree> = {}
    for (const path of Object.keys(rawMap).sort()) {
      const filename = path.split('/').pop() ?? path
      const moduleKey = filename.endsWith(suffix) ? filename.slice(0, -suffix.length) : filename
      res[moduleKey] = unwrapModuleExport(rawMap[path])
    }
    return res
  }

  return {
    zhCN: normalizeModules(zhCNModuleFiles, '.zh-CN.ts'),
    enUS: normalizeModules(enUSModuleFiles, '.en-US.ts'),
  }
}

export const mergedZhCNMessages = buildLocaleMessages(zhCNMessages, zhCNModuleFiles)
export const mergedEnUSMessages = buildLocaleMessages(enUSMessages, enUSModuleFiles)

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
    'zh-CN': mergedZhCNMessages as typeof zhCNMessages,
    'en-US': mergedEnUSMessages as typeof enUSMessages,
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
  '/system/dept': 'routes.dept',
  dept: 'routes.dept',
  '/system/post': 'routes.post',
  post: 'routes.post',
  '/system/role': 'routes.role',
  role: 'routes.role',
  '/system/menu': 'routes.menu',
  menu: 'routes.menu',
  '/system/api': 'routes.api',
  api: 'routes.api',
  '/system/dict': 'routes.dict',
  dict: 'routes.dict',
  '/system/config': 'routes.config',
  config: 'routes.config',
  '/system/site': 'routes.site',
  site: 'routes.site',
  '/system/file': 'routes.file',
  file: 'routes.file',
  '/system/notice': 'routes.notice',
  notice: 'routes.notice',
  '/system/job': 'routes.job',
  job: 'routes.job',
  '/system/backup': 'routes.backup',
  backup: 'routes.backup',
  '/system/online': 'routes.online',
  online: 'routes.online',
  '/system/monitor': 'routes.monitor',
  monitor: 'routes.monitor',
  '/system/loginlog': 'routes.loginlog',
  loginlog: 'routes.loginlog',
  '/system/operatelog': 'routes.operatelog',
  operatelog: 'routes.operatelog',
  '/system/auditlog': 'routes.auditlog',
  auditlog: 'routes.auditlog',
  '/system/errorlog': 'routes.errorlog',
  errorlog: 'routes.errorlog',
  '/system/ai-model': 'routes.aiModel',
  'ai-model': 'routes.aiModel',
  '/system/ai-analytics': 'routes.aiAnalytics',
  'ai-analytics': 'routes.aiAnalytics',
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
