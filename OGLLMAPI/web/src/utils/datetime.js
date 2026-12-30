export function parseServerDateTime(value) {
  if (!value) return null
  if (value instanceof Date) return value

  const raw = String(value).trim()
  if (!raw) return null

  const normalized = raw.includes('T') ? raw : raw.replace(' ', 'T')
  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/.test(normalized)
  const parseInput = hasTimezone
    ? normalized
    : /^\d{4}-\d{2}-\d{2}$/.test(normalized)
      ? `${normalized}T00:00:00`
      : normalized
  const date = new Date(parseInput)

  return Number.isNaN(date.getTime()) ? null : date
}

export function formatServerDateTime(value, locale = 'zh-CN') {
  const date = parseServerDateTime(value)
  if (!date) return ''
  return date.toLocaleString(locale, { hour12: false })
}
