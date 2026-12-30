export function getBillingDisplayPolicy(user = {}) {
  const isSuperAdmin = Boolean(user?.isSuperAdmin) || user?.role === 'super_admin'
  return {
    showCharge: true,
    showCost: isSuperAdmin,
    chargeLabel: isSuperAdmin ? '收入' : '扣费',
  }
}

export function formatCurrency(value) {
  return `¥${(Number(value) || 0).toFixed(6)}`
}

export function formatChargeText(value, policy = getBillingDisplayPolicy()) {
  return `${policy.chargeLabel || '扣费'} ${formatCurrency(value)}`
}

export function formatCostText(value, policy = getBillingDisplayPolicy()) {
  if (!policy.showCost || value == null) return ''
  return `成本 ${formatCurrency(value)}`
}

export function formatRunStatsSummary(stats, policy = getBillingDisplayPolicy(), fallbackMode = 'token') {
  if (!stats || stats.pending) return ''
  const parts = []
  const mode = stats.pricing_mode || fallbackMode

  if (mode === 'request') {
    parts.push(`${stats.billed_requests || 1} 次`)
  } else if (mode === 'second') {
    parts.push(`${stats.billed_seconds || 0} 秒`)
  } else {
    parts.push(`${stats.total_tokens || 0} tokens`)
  }

  if (policy.showCharge) {
    parts.push(formatChargeText(stats.charge, policy))
  }

  const costText = formatCostText(stats.cost, policy)
  if (costText) parts.push(costText)

  if (stats.estimated) parts.push('估算')
  if (stats.latency_ms) parts.push(`${stats.latency_ms}ms`)
  return parts.join(' · ')
}
