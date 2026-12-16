export interface TokenViolation {
  file: string
  line: number
  col: number
  rule: string
  snippet: string
  hint: string
}

export function scanContent(content: string, relativePath: string): TokenViolation[]
