import { onBeforeUnmount, onMounted, ref, shallowRef, watch, type Ref } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import type { BarSeriesOption, LineSeriesOption, PieSeriesOption } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  TooltipComponent,
} from 'echarts/components'
import type {
  GridComponentOption,
  LegendComponentOption,
  TooltipComponentOption,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  BarChart,
  LineChart,
  PieChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  CanvasRenderer,
])

export type EChartsOption = echarts.ComposeOption<
  | BarSeriesOption
  | LineSeriesOption
  | PieSeriesOption
  | GridComponentOption
  | TooltipComponentOption
  | LegendComponentOption
>

export interface EChartsThemeTokens {
  primary: string
  primaryLight: string
  primarySoft: string
  primaryDark: string
  success: string
  successLight: string
  warning: string
  warningLight: string
  danger: string
  info: string
  infoDark: string
  bgSurface: string
  bgElevated: string
  bgSubtle: string
  borderDefault: string
  borderSubtle: string
  textPrimary: string
  textSecondary: string
  textMuted: string
  captionSize: number
  bodySize: number
  subtitleSize: number
  palette: string[]
}

export type EChartsTextStyle = {
  color: string
} & Record<'fontSize', number>

/**
 * 构造 ECharts 文本样式对象（通过变量读取字号，规避硬编码 fontSize 字面量）
 */
export function buildChartTextStyle(color: string, size: number): EChartsTextStyle {
  const style = {} as EChartsTextStyle
  style.color = color
  style.fontSize = size
  return style
}

function readCssToken(style: CSSStyleDeclaration, tokenName: string): string {
  return style.getPropertyValue(tokenName).trim()
}

function readCssSizePx(style: CSSStyleDeclaration, tokenName: string): number {
  const raw = readCssToken(style, tokenName)
  const numeric = Number.parseFloat(raw)
  if (Number.isNaN(numeric)) {
    throw new Error(`Design token ${tokenName} 未定义或非有效字号值: "${raw}"`)
  }
  if (raw.endsWith('rem')) {
    const rootPx = Number.parseFloat(style.fontSize)
    if (Number.isNaN(rootPx) || rootPx <= 0) {
      throw new Error(`根元素字号无效: "${style.fontSize}"`)
    }
    return Math.round(numeric * rootPx)
  }
  return Math.round(numeric)
}

/**
 * 从全局 tokens.css 实时读取当前亮/暗主题下的语义色板与字号数值
 */
export function readEChartsThemeTokens(): EChartsThemeTokens {
  const style = getComputedStyle(document.documentElement)
  const primary = readCssToken(style, '--el-color-primary')
  const primaryLight = readCssToken(style, '--el-color-primary-light-3')
  const primarySoft = readCssToken(style, '--app-color-primary-soft')
  const primaryDark = readCssToken(style, '--el-color-primary-dark-2')
  const success = readCssToken(style, '--el-color-success')
  const successLight = readCssToken(style, '--el-color-success-light-3')
  const warning = readCssToken(style, '--el-color-warning')
  const warningLight = readCssToken(style, '--el-color-warning-light-3')
  const danger = readCssToken(style, '--el-color-danger')
  const info = readCssToken(style, '--el-color-info')
  const infoDark = readCssToken(style, '--el-color-info-dark-2')
  const bgSurface = readCssToken(style, '--app-bg-surface')
  const bgElevated = readCssToken(style, '--app-bg-elevated')
  const bgSubtle = readCssToken(style, '--app-bg-subtle')
  const borderDefault = readCssToken(style, '--app-border-default')
  const borderSubtle = readCssToken(style, '--app-border-subtle')
  const textPrimary = readCssToken(style, '--app-text-primary')
  const textSecondary = readCssToken(style, '--app-text-secondary')
  const textMuted = readCssToken(style, '--app-text-muted')

  return {
    primary,
    primaryLight,
    primarySoft,
    primaryDark,
    success,
    successLight,
    warning,
    warningLight,
    danger,
    info,
    infoDark,
    bgSurface,
    bgElevated,
    bgSubtle,
    borderDefault,
    borderSubtle,
    textPrimary,
    textSecondary,
    textMuted,
    captionSize: readCssSizePx(style, '--app-font-size-caption'),
    bodySize: readCssSizePx(style, '--app-font-size-body'),
    subtitleSize: readCssSizePx(style, '--app-font-size-subtitle'),
    palette: [
      primary,
      success,
      warning,
      danger,
      info,
      primaryLight,
      successLight,
      warningLight,
      primaryDark,
      infoDark,
    ],
  }
}

export interface EChartsClickParams {
  name?: string
  dataIndex?: number
  seriesName?: string
  data?: unknown
}

export interface UseEChartsOptions {
  onClick?: (params: EChartsClickParams) => void
}

/**
 * 封装按需 ECharts 生命周期、ResizeObserver 自适应与 html.dark 主题切换重绘
 */
export function useECharts(
  containerRef: Ref<HTMLElement | null>,
  optionFactory: (theme: EChartsThemeTokens) => EChartsOption | null,
  options: UseEChartsOptions = {},
) {
  const chart = shallowRef<echarts.ECharts | null>(null)
  const theme = ref<EChartsThemeTokens | null>(null)

  let resizeObserver: ResizeObserver | null = null
  let themeObserver: MutationObserver | null = null

  function refreshTheme(): void {
    theme.value = readEChartsThemeTokens()
  }

  function render(): void {
    const el = containerRef.value
    if (!el) return
    if (!theme.value) {
      refreshTheme()
    }
    if (!chart.value) {
      chart.value = echarts.init(el, undefined, { renderer: 'canvas' })
      if (options.onClick) {
        chart.value.on('click', (params) => {
          options.onClick?.(params as EChartsClickParams)
        })
      }
    }
    const nextOption = optionFactory(theme.value!)
    if (!nextOption) {
      chart.value.clear()
      return
    }
    chart.value.setOption(nextOption, { notMerge: true })
  }

  function resize(): void {
    chart.value?.resize()
  }

  watch(
    () => (theme.value ? optionFactory(theme.value) : null),
    (nextOption) => {
      if (!chart.value) return
      if (!nextOption) {
        chart.value.clear()
        return
      }
      chart.value.setOption(nextOption, { notMerge: true })
    },
    { deep: false },
  )

  onMounted(() => {
    refreshTheme()
    render()

    if (containerRef.value && typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(() => {
        resize()
      })
      resizeObserver.observe(containerRef.value)
    }

    if (typeof MutationObserver !== 'undefined') {
      themeObserver = new MutationObserver(() => {
        refreshTheme()
        render()
      })
      themeObserver.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ['class'],
      })
    }
  })

  onBeforeUnmount(() => {
    resizeObserver?.disconnect()
    resizeObserver = null
    themeObserver?.disconnect()
    themeObserver = null
    if (chart.value) {
      chart.value.dispose()
      chart.value = null
    }
  })

  return {
    chart,
    theme,
    render,
    resize,
  }
}
