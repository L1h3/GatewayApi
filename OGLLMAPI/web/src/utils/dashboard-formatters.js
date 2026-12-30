const currencyUnits = new Set(['CNY', 'RMB', '人民币', '¥'])

export function clampPercent(value) {
  const number = Number(value)
  if (!Number.isFinite(number)) return 0
  return Math.min(100, Math.max(0, number))
}

function isCurrencyBalanceUnit(unit) {
  const text = String(unit || '').trim()
  return currencyUnits.has(text) || currencyUnits.has(text.toUpperCase())
}

function formatAmount(value, unit) {
  const number = Number(value || 0)
  if (isCurrencyBalanceUnit(unit)) {
    return `¥${number.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
  }
  const suffix = String(unit || '').trim()
  const formatted = number.toLocaleString('zh-CN', { maximumFractionDigits: 6 })
  return suffix ? `${formatted} ${suffix}` : formatted
}

export function formatDashboardBalance(channel = {}, balanceAlert = null) {
  const value = balanceAlert
    ? balanceAlert.estimated_balance
    : channel.estimated_balance ?? channel.reported_balance ?? channel.balance
  if (value === undefined || value === null || value === '') return '未同步'
  const unit = channel.balance_unit || channel.reported_balance_currency || balanceAlert?.unit || ''
  return formatAmount(value, unit)
}

export function dashboardFreshnessText(value) {
  const labels = {
    fresh: '新鲜',
    stale: '偏旧',
    expired: '已过期',
    unknown: '未知',
    disabled: '未启用',
    not_applicable: '不适用',
  }
  return labels[value] || value || '未同步'
}

export function dashboardChannelStatus(channel = {}, balanceAlert = null) {
  if (channel?.is_active === false) return 'disabled'
  if (channel?.status && channel.status !== 'active') return channel.status
  if (balanceAlert?.status === 'exhausted' || balanceAlert?.status === 'critical') return 'down'
  if (balanceAlert) return 'degraded'
  return channel?.status || 'unknown'
}

export function sparklinePoints(values) {
  const normalized = (values || []).map(value => Number(value || 0))
  const data = normalized.length === 1 ? [normalized[0], normalized[0]] : (normalized.length ? normalized : [0, 0, 0])
  const max = Math.max(...data)
  const min = Math.min(...data)
  const isFlat = max === min
  const range = max - min || 1
  const width = 96
  const height = 28
  const step = data.length > 1 ? width / (data.length - 1) : width

  return data.map((value, index) => {
    const x = index * step
    const y = isFlat ? height / 2 : height - ((value - min) / range) * 20 - 4
    return `${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
}
