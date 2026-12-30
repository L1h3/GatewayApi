import test from 'node:test'
import assert from 'node:assert/strict'

import {
  alertRuleMetricConfigs,
  fromDisplayThreshold,
  getCustomAlertRuleMetricOptions,
  getDefaultAlertRuleValues,
  toDisplayThreshold,
} from './alert-rule-form.js'

test('displays error rate thresholds as percentages and saves them as ratios', () => {
  assert.equal(toDisplayThreshold('error_rate', 0.5), 50)
  assert.equal(fromDisplayThreshold('error_rate', 50), 0.5)
})

test('keeps non-percentage thresholds in their native units', () => {
  assert.equal(toDisplayThreshold('latency_avg', 30000), 30000)
  assert.equal(fromDisplayThreshold('latency_avg', 30000), 30000)
  assert.equal(toDisplayThreshold('balance', 10), 10)
  assert.equal(fromDisplayThreshold('balance', 10), 10)
})

test('provides production-ready defaults by metric', () => {
  assert.deepEqual(getDefaultAlertRuleValues('error_rate'), {
    operator: 'gte',
    threshold: 0.5,
    window_minutes: 15,
  })
  assert.deepEqual(getDefaultAlertRuleValues('request_count'), {
    operator: 'gte',
    threshold: 300,
    window_minutes: 5,
  })
  assert.deepEqual(getDefaultAlertRuleValues('balance'), {
    operator: 'lte',
    threshold: 10,
    window_minutes: 60,
  })
})

test('names balance rule metric as organization-only to avoid mixing balance objects', () => {
  assert.equal(alertRuleMetricConfigs.balance.label, '组织最低余额')
  assert.equal(alertRuleMetricConfigs.balance.optionLabel, '组织最低余额')
  assert.equal(alertRuleMetricConfigs.balance.thresholdLabel, '组织余额阈值')
  assert.match(alertRuleMetricConfigs.balance.hint, /只统计启用组织的账户余额/)
  assert.doesNotMatch(alertRuleMetricConfigs.balance.hint, /供应商/)
})

test('custom rule metric options exclude built-in balance thresholds', () => {
  const values = getCustomAlertRuleMetricOptions().map(option => option.value)

  assert.deepEqual(values, ['error_rate', 'latency_avg', 'ttft_avg', 'request_count'])
  assert.equal(values.includes('balance'), false)
})
