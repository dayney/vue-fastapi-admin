import { describe, expect, it } from 'vitest'
import {
  DEFAULT_LOCALE,
  buildLocaleMessages,
  deepMergeMessages,
  getElementLocale,
  getLocaleModuleMaps,
  mergedEnUSMessages,
  mergedZhCNMessages,
  normalizeLocale,
  resolveRouteTitle,
} from '@/i18n'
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

  it('所有模块化 locales/modules/*.{zh-CN,en-US}.ts 必须成对存在且键值 100% 对称', () => {
    const { zhCN: zhModules, enUS: enModules } = getLocaleModuleMaps()
    expect(Object.keys(zhModules).sort()).toEqual(Object.keys(enModules).sort())
    for (const moduleName of Object.keys(zhModules)) {
      const zhModKeys = collectLeafKeys(zhModules[moduleName] ?? {})
      const enModKeys = collectLeafKeys(enModules[moduleName] ?? {})
      expect(zhModKeys).toEqual(enModKeys)
    }
    expect(collectLeafKeys(mergedZhCNMessages)).toEqual(collectLeafKeys(mergedEnUSMessages))
  })

  it('deepMergeMessages 与 buildLocaleMessages 应支持按模块深度合并而不覆盖同级命名空间', () => {
    const base = { views: { user: { title: '用户管理' } } }
    const merged = buildLocaleMessages(base, {
      './locales/modules/post.zh-CN.ts': { default: { views: { post: { title: '岗位管理' } } } },
      './locales/modules/dict.zh-CN.ts': { views: { dict: { title: '数据字典' } } },
    })
    expect(deepMergeMessages({ a: { b: 1 } }, { a: { c: 2 } })).toEqual({ a: { b: 1, c: 2 } })
    expect(merged).toEqual({
      views: {
        user: { title: '用户管理' },
        post: { title: '岗位管理' },
        dict: { title: '数据字典' },
      },
    })
  })

  it('resolveRouteTitle 应优先支持 titleKey 与全部 19 个系统菜单路径翻译，未命中时回退后端原名', () => {
    expect(resolveRouteTitle({ titleKey: 'routes.workbench' })).toBe('工作台')
    expect(resolveRouteTitle({ title: '用户管理' }, 'user')).toBe('用户管理')
    expect(resolveRouteTitle({ title: '定时任务' }, '/system/job')).toBe('定时任务')
    expect(resolveRouteTitle({ title: '异常日志' }, 'errorlog')).toBe('异常日志')
    expect(resolveRouteTitle({ title: '自定义模块' }, '/custom-biz')).toBe('自定义模块')
  })
})
