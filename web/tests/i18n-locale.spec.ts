import { describe, expect, it } from 'vitest'
import { DEFAULT_LOCALE, getElementLocale, normalizeLocale, resolveRouteTitle } from '@/i18n'
import zhCN from '@/i18n/locales/zh-CN.json'
import enUS from '@/i18n/locales/en-US.json'

function collectLeafKeys(obj: Record<string, unknown>, prefix = ''): string[] {
  const keys: string[] = []
  for (const [k, v] of Object.entries(obj)) {
    const nextKey = prefix ? `${prefix}.${k}` : k
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      keys.push(...collectLeafKeys(v as Record<string, unknown>, nextKey))
    } else {
      keys.push(nextKey)
    }
  }
  return keys.sort()
}

describe('i18n 国际化底座与双语对称性', () => {
  it('默认语言应统一为 zh-CN，并兼容迁移旧 cn/en 缓存值', () => {
    expect(DEFAULT_LOCALE).toBe('zh-CN')
    expect(normalizeLocale('cn')).toBe('zh-CN')
    expect(normalizeLocale('zh-CN')).toBe('zh-CN')
    expect(normalizeLocale('en')).toBe('en-US')
    expect(normalizeLocale('en-US')).toBe('en-US')
    expect(normalizeLocale(null)).toBe('zh-CN')
    expect(normalizeLocale('unknown')).toBe('zh-CN')
  })

  it('Element Plus 语言包映射应与语言标识匹配', () => {
    expect(getElementLocale('zh-CN').name).toBe('zh-cn')
    expect(getElementLocale('en-US').name).toBe('en')
  })

  it('zh-CN.json 与 en-US.json 词条键名必须 100% 完全对称', () => {
    const zhKeys = collectLeafKeys(zhCN)
    const enKeys = collectLeafKeys(enUS)
    expect(zhKeys).toEqual(enKeys)
  })

  it('resolveRouteTitle 应优先支持 titleKey 与系统菜单路径翻译，未命中时回退后端原名', () => {
    expect(resolveRouteTitle({ titleKey: 'routes.workbench' })).toBe('工作台')
    expect(resolveRouteTitle({ title: '用户管理' }, 'user')).toBe('用户管理')
    expect(resolveRouteTitle({ title: '自定义模块' }, '/custom-biz')).toBe('自定义模块')
  })
})
