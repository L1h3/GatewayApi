const numberOr = (value, fallback = 0) => {
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric : fallback
}

export const alertRuleMetricConfigs = {
  error_rate: {
    label: '错误率',
    optionLabel: '错误率',
    thresholdLabel: '错误率阈值',
    unit: '%',
    hint: '50 表示 50%。系统保存为 0.5，用于统计窗口内失败请求占比。',
    min: 0,
    max: 100,
    step: 5,
    precision: 1,
    defaultOperator: 'gte',
    defaultThreshold: 0.5,
    defaultWindowMinutes: 15,
  },
  latency_avg: {
    label: '平均延迟',
    optionLabel: '平均延迟(ms)',
    thresholdLabel: '平均延迟阈值',
    unit: 'ms',
    hint: '统计窗口内平均响应耗时，单位毫秒。',
    min: 0,
    max: 120000,
    step: 1000,
    precision: 0,
    defaultOperator: 'gte',
    defaultThreshold: 30000,
    defaultWindowMinutes: 15,
  },
  ttft_avg: {
    label: '平均TTFT',
    optionLabel: '平均TTFT(ms)',
    thresholdLabel: 'TTFT 阈值',
    unit: 'ms',
    hint: '统计窗口内平均首 Token 延迟，单位毫秒。',
    min: 0,
    max: 60000,
    step: 1000,
    precision: 0,
    defaultOperator: 'gte',
    defaultThreshold: 15000,
    defaultWindowMinutes: 15,
  },
  request_count: {
    label: '请求数',
    optionLabel: '请求数',
    thresholdLabel: '请求数阈值',
    unit: '次',
    hint: '统计窗口内命中的调用次数，适合做流量突增观察。',
    min: 0,
    max: 100000,
    step: 10,
    precision: 0,
    defaultOperator: 'gte',
    defaultThreshold: 300,
    defaultWindowMinutes: 5,
  },
  balance: {
    label: '组织最低余额',
    optionLabel: '组织最低余额',
    thresholdLabel: '组织余额阈值',
    unit: '元',
    hint: '只统计启用组织的账户余额；其他余额类型请在规则设置的内置余额规则中配置。',
    customRule: false,
    min: 0,
    max: 100000,
    step: 10,
    precision: 2,
    defaultOperator: 'lte',
    defaultThreshold: 10,
    defaultWindowMinutes: 60,
  },
}

export function getAlertRuleMetricConfig(metric) {
  return alertRuleMetricConfigs[metric] || alertRuleMetricConfigs.error_rate
}

export function getCustomAlertRuleMetricOptions() {
  return Object.entries(alertRuleMetricConfigs)
    .filter(([, config]) => config.customRule !== false)
    .map(([value, config]) => ({
      value,
      label: config.optionLabel,
    }))
}

export function toDisplayThreshold(metric, threshold) {
  const rawValue = numberOr(threshold)
  if (metric === 'error_rate') {
    return Number((rawValue * 100).toFixed(2))
  }
  return rawValue
}

export function fromDisplayThreshold(metric, threshold) {
  const displayValue = numberOr(threshold)
  if (metric === 'error_rate') {
    return Number((displayValue / 100).toFixed(4))
  }
  return displayValue
}

export function formatRuleThreshold(metric, threshold) {
  const config = getAlertRuleMetricConfig(metric)
  const value = toDisplayThreshold(metric, threshold)
  return `${value}${config.unit}`
}

export function getDefaultAlertRuleValues(metric) {
  const config = getAlertRuleMetricConfig(metric)
  return {
    operator: config.defaultOperator,
    threshold: config.defaultThreshold,
    window_minutes: config.defaultWindowMinutes,
  }
}
