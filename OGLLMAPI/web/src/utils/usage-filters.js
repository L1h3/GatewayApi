export const USAGE_PERIOD_OPTIONS = [
  { value: 'today', label: '今日' },
  { value: 'week', label: '本周' },
  { value: 'month', label: '本月' },
  { value: 'all', label: '全部' },
]

export function isAllUsageRange(days) {
  return String(days ?? '').toLowerCase() === 'all'
}

export function usagePeriodText(days) {
  const value = normalizeUsagePeriod(days)
  if (value === 'today') return '今日'
  if (value === 'week') return '本周'
  if (value === 'month') return '本月'
  return '所有时间'
}

export function normalizeUsagePeriod(value) {
  if (typeof value !== 'string') {
    if (value === 1) return 'today'
    if (value === 7) return 'week'
    if (value === 30) return 'month'
    return 'all'
  }
  const normalized = value.trim().toLowerCase()
  if (['today', '1'].includes(normalized)) return 'today'
  if (['week', 'this_week', '7'].includes(normalized)) return 'week'
  if (['month', 'this_month', '30'].includes(normalized)) return 'month'
  return 'all'
}

function localRangeStart(period, now) {
  const end = new Date(now)
  if (period === 'today') {
    return new Date(end.getFullYear(), end.getMonth(), end.getDate())
  }
  if (period === 'week') {
    const start = new Date(end.getFullYear(), end.getMonth(), end.getDate())
    const day = start.getDay()
    const daysSinceMonday = day === 0 ? 6 : day - 1
    start.setDate(start.getDate() - daysSinceMonday)
    return start
  }
  if (period === 'month') {
    return new Date(end.getFullYear(), end.getMonth(), 1)
  }
  return null
}

export function buildUsageDateParams(days, now = new Date()) {
  const period = normalizeUsagePeriod(days)
  if (period === 'all') return {}
  const end = new Date(now)
  const start = localRangeStart(period, end)
  return {
    start_date: start.toISOString(),
    end_date: end.toISOString(),
  }
}

export function buildUsageSummaryParams(days, now = new Date()) {
  const period = normalizeUsagePeriod(days)
  return period === 'all' ? { days: 'all' } : buildUsageDateParams(period, now)
}

export function buildUsageErrorAnalysisParams(days, now = new Date()) {
  const period = normalizeUsagePeriod(days)
  return period === 'all' ? { days: 'all' } : buildUsageDateParams(period, now)
}

export function parseUsageDaysParam(value) {
  return normalizeUsagePeriod(value)
}
