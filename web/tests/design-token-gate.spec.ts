import { describe, expect, it } from 'vitest'
import { scanContent } from '../scripts/check-design-tokens.mjs'

describe('Design Token 门禁扫描器', () => {
  it('合法语义 Token 类与 CSS 变量应放行，白名单 tokens.css 不受拦截', () => {
    const validVue = `
      <template>
        <div class="bg-surface text-fg border border-default rounded-xl p-5">
          <h1 class="text-title text-primary">标题</h1>
          <p class="text-body text-fg-secondary">说明文字</p>
        </div>
      </template>
      <style scoped>
      .custom-box {
        color: var(--app-text-primary);
        font-size: var(--app-font-size-body);
      }
      </style>
    `
    expect(scanContent(validVue, 'src/views/demo/index.vue')).toEqual([])

    const tokensCss = `:root { --el-color-primary: #2563eb; --app-font-size-body: 0.875rem; }`
    expect(scanContent(tokensCss, 'src/styles/tokens.css')).toEqual([])
  })

  it('必须拦截十六进制色值 (#xxx / bg-[#...])', () => {
    const bad = `<div class="bg-[#f5f6fb]" style="color: #333">test</div>`
    const hits = scanContent(bad, 'src/views/demo/index.vue')
    expect(hits.map((h) => h.rule)).toEqual(['no-raw-hex-color', 'no-raw-hex-color'])
  })

  it('必须拦截 rgb/rgba/hsl/oklch/color-mix 颜色函数', () => {
    const bad = `.box { background: rgba(15, 23, 42, 0.5); border-color: oklch(0.6 0.2 250); }`
    const hits = scanContent(bad, 'src/styles/extra.css')
    expect(hits.map((h) => h.rule)).toEqual(['no-raw-color-function', 'no-raw-color-function'])
  })

  it('必须拦截硬编码 font-size / fontSize 数值', () => {
    const bad = `<div style="font-size: 14px">a</div><script>const s = { fontSize: '16px' }</script>`
    const hits = scanContent(bad, 'src/components/Demo.vue')
    expect(hits.map((h) => h.rule)).toEqual(['no-raw-font-size', 'no-raw-font-size'])
  })

  it('必须拦截 Tailwind 任意字号 syntax (text-[14px])', () => {
    const bad = `<span class="text-[14px] text-fg">hi</span>`
    const hits = scanContent(bad, 'src/components/Demo.vue')
    expect(hits.map((h) => h.rule)).toEqual(['no-arbitrary-text-size'])
  })

  it('必须拦截 Tailwind 默认色板与默认字号类名残留', () => {
    const bad = `<div class="bg-slate-50 bg-white text-gray-500 text-sm text-xl">bad</div>`
    const hits = scanContent(bad, 'src/components/Demo.vue')
    expect(hits.some((h) => h.rule === 'no-tailwind-palette-class')).toBe(true)
    expect(hits.some((h) => h.rule === 'no-tailwind-default-text-size')).toBe(true)
  })
})
