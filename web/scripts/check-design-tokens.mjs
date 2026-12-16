import { readdirSync, readFileSync, statSync } from 'node:fs'
import { extname, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const TARGET_EXTENSIONS = new Set(['.vue', '.ts', '.tsx', '.css', '.scss'])
const WHITELIST_RELATIVE_PATHS = new Set(['src/styles/tokens.css'])
const IGNORED_RELATIVE_PATHS = new Set([
  'src/types/auto-imports.d.ts',
  'src/types/components.d.ts',
])

const TAILWIND_PALETTE_RE =
  /(?:^|[\s"'`:/])((?:bg|text|border|ring|outline|fill|stroke|from|via|to|divide|accent|caret|decoration)-(?:white|black|(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)(?:-\d{2,3})?)(?:\/\d{1,3})?)(?=[\s"'`]|$)/g

const TAILWIND_DEFAULT_TEXT_SIZE_RE =
  /(?:^|[\s"'`:/])(text-(?:xs|sm|base|lg|xl|[2-9]xl))(?=[\s"'`]|$)/g

const TAILWIND_ARBITRARY_FONT_SIZE_RE =
  /(?:^|[\s"'`:/])(text-\[\s*(?:[\d.]+(?:px|rem|em|pt|%)|length:[^\]]+)\s*\])(?=[\s"'`]|$)/g

const CSS_COLOR_FUNCTION_RE = /\b(?:rgb|rgba|hsl|hsla|oklch|oklab|color-mix)\s*\(/gi

const HEX_COLOR_RE = /#[0-9a-fA-F]{3,8}\b/g

const CSS_FONT_SIZE_RE = /(?:font-size|fontSize)\s*:\s*(['"`]?)([^;\n}"'`]+)\1/g

/**
 * 计算字符索引在文本中的 1-based 行号与列号
 */
function getLineAndCol(content, index) {
  const before = content.slice(0, index)
  const lines = before.split('\n')
  return {
    line: lines.length,
    col: lines[lines.length - 1].length + 1,
  }
}

/**
 * 检查匹配到的 #hex 是否属于 Vue 具名插槽或 HTML ID 锚点而非色值
 */
function isTemplateSlotOrDomId(content, index) {
  const prevSlice = content.slice(Math.max(0, index - 24), index)
  // 例如 <template #add> 或 href="#app"
  if (/<template\s+$/.test(prevSlice) || /href\s*=\s*["']$/.test(prevSlice)) {
    return true
  }
  return false
}

/**
 * 扫描单个文件内容，返回 Design Token 违规清单
 * @param {string} content 文件内容
 * @param {string} relativePath 相对于 web/ 的 POSIX 路径
 */
export function scanContent(content, relativePath) {
  const normalized = relativePath.replace(/\\/g, '/')
  if (WHITELIST_RELATIVE_PATHS.has(normalized) || IGNORED_RELATIVE_PATHS.has(normalized)) {
    return []
  }

  const violations = []

  const pushViolation = (rule, index, snippet, hint) => {
    const { line, col } = getLineAndCol(content, index)
    violations.push({ file: normalized, line, col, rule, snippet, hint })
  }

  // 1. 十六进制色值 (#xxx / #xxxxxx / #xxxxxxxx)
  for (const match of content.matchAll(HEX_COLOR_RE)) {
    const idx = match.index ?? 0
    if (isTemplateSlotOrDomId(content, idx)) continue
    // 排除仅 3/4/6/8 位之外的长度（HEX_COLOR_RE 已限制 3..8，这里再剔除 5/7 位）
    const hexBody = match[0].slice(1)
    if (![3, 4, 6, 8].includes(hexBody.length)) continue
    pushViolation(
      'no-raw-hex-color',
      idx,
      match[0],
      '请使用 src/styles/tokens.css 中定义的语义颜色变量或 Tailwind 语义类（如 bg-surface / text-fg / text-primary）',
    )
  }

  // 2. CSS 颜色函数 (rgb / rgba / hsl / hsla / oklch / oklab / color-mix)
  for (const match of content.matchAll(CSS_COLOR_FUNCTION_RE)) {
    pushViolation(
      'no-raw-color-function',
      match.index ?? 0,
      match[0],
      '禁止直接使用 rgb/rgba/hsl/oklch/color-mix 等颜色函数，请改用 tokens.css 变量',
    )
  }

  // 3. 硬编码 font-size / fontSize
  for (const match of content.matchAll(CSS_FONT_SIZE_RE)) {
    const rawValue = (match[2] ?? '').trim()
    if (
      !rawValue ||
      rawValue.startsWith('var(--') ||
      ['inherit', 'initial', 'unset'].includes(rawValue)
    ) {
      continue
    }
    pushViolation(
      'no-raw-font-size',
      match.index ?? 0,
      match[0].trim(),
      '禁止硬编码 font-size，请改用 var(--app-font-size-*) 或 Tailwind 语义类（text-caption/text-body/text-title/...）',
    )
  }

  // 4. Tailwind 任意字号语法 (text-[14px], text-[0.875rem], text-[length:...])
  for (const match of content.matchAll(TAILWIND_ARBITRARY_FONT_SIZE_RE)) {
    const token = match[1] ?? match[0]
    const tokenOffset = (match.index ?? 0) + match[0].indexOf(token)
    pushViolation(
      'no-arbitrary-text-size',
      tokenOffset,
      token,
      '禁止使用任意字号类，请改用语义字号类（text-caption/text-body/text-subtitle/text-title/text-heading/text-display/text-hero）',
    )
  }

  // 5. Tailwind 原生调色板与默认字号类名残留
  for (const match of content.matchAll(TAILWIND_PALETTE_RE)) {
    const token = match[1] ?? match[0]
    const tokenOffset = (match.index ?? 0) + match[0].indexOf(token)
    pushViolation(
      'no-tailwind-palette-class',
      tokenOffset,
      token,
      'Tailwind 默认调色板已被清空，请改用语义色类（bg-canvas/bg-surface/bg-subtle/text-fg/border-default/bg-primary/...）',
    )
  }

  for (const match of content.matchAll(TAILWIND_DEFAULT_TEXT_SIZE_RE)) {
    const token = match[1] ?? match[0]
    const tokenOffset = (match.index ?? 0) + match[0].indexOf(token)
    pushViolation(
      'no-tailwind-default-text-size',
      tokenOffset,
      token,
      'Tailwind 默认字号已被清空，请改用语义字号类（text-caption/text-body/text-subtitle/text-title/...）',
    )
  }

  return violations
}

function collectFiles(dir) {
  const results = []
  for (const entry of readdirSync(dir)) {
    const fullPath = resolve(dir, entry)
    const stat = statSync(fullPath)
    if (stat.isDirectory()) {
      results.push(...collectFiles(fullPath))
    } else if (TARGET_EXTENSIONS.has(extname(fullPath))) {
      results.push(fullPath)
    }
  }
  return results
}

function runCli() {
  const scriptDir = fileURLToPath(new URL('.', import.meta.url))
  const webRoot = resolve(scriptDir, '..')
  const srcRoot = resolve(webRoot, 'src')
  const files = collectFiles(srcRoot)
  const allViolations = []

  for (const file of files) {
    const rel = relative(webRoot, file)
    const content = readFileSync(file, 'utf-8')
    allViolations.push(...scanContent(content, rel))
  }

  if (allViolations.length > 0) {
    console.error(`\n❌ Design Token 门禁拦截：发现 ${allViolations.length} 处违规硬编码：\n`)
    for (const v of allViolations) {
      console.error(`  ${v.file}:${v.line}:${v.col}  [${v.rule}] "${v.snippet}"`)
      console.error(`    ↳ ${v.hint}\n`)
    }
    process.exit(1)
  }

  console.log(`✅ Design Token 门禁通过：已扫描 ${files.length} 个文件，0 处硬编码色值或字号违规。`)
}

const isCli =
  typeof process !== 'undefined' &&
  Array.isArray(process.argv) &&
  Boolean(process.argv[1]) &&
  import.meta.url.startsWith('file:') &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)

if (isCli) {
  runCli()
}
