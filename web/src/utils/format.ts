import dayjs from 'dayjs'

export function formatDateTime(time: string | number | Date | null | undefined, pattern = 'YYYY-MM-DD HH:mm:ss'): string {
  if (!time) return '-'
  const parsed = dayjs(time)
  return parsed.isValid() ? parsed.format(pattern) : '-'
}

export function formatDate(time: string | number | Date | null | undefined, pattern = 'YYYY-MM-DD'): string {
  return formatDateTime(time, pattern)
}

export function safeFormatJson(raw: unknown): string {
  if (raw === null || raw === undefined || raw === '') {
    return ''
  }
  if (typeof raw === 'string') {
    const trimmed = raw.trim()
    if (!trimmed) return ''
    try {
      return JSON.stringify(JSON.parse(trimmed), null, 2)
    } catch {
      return raw
    }
  }
  try {
    return JSON.stringify(raw, null, 2)
  } catch {
    return String(raw)
  }
}

export function isExternalUrl(path: string): boolean {
  return /^(https?:|mailto:|tel:)/.test(path)
}
