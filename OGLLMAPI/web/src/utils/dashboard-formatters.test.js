import assert from 'node:assert/strict'
import test from 'node:test'

import {
  clampPercent,
  dashboardChannelStatus,
  dashboardFreshnessText,
  formatDashboardBalance,
  sparklinePoints,
} from './dashboard-formatters.js'

test('dashboard balance respects non-currency supplier units', () => {
  assert.equal(formatDashboardBalance({ reported_balance: 18438, balance_unit: '积分' }), '18,438 积分')
  assert.equal(formatDashboardBalance({ estimated_balance: 975.69, balance_unit: 'CNY' }), '¥975.69')
  assert.equal(formatDashboardBalance({ reported_balance: null, balance_unit: 'CNY' }), '未同步')
})

test('dashboard channel status treats inactive suppliers as disabled', () => {
  assert.equal(dashboardChannelStatus({ is_active: false, status: 'active' }), 'disabled')
  assert.equal(dashboardChannelStatus({ is_active: true, status: 'active' }), 'active')
  assert.equal(dashboardChannelStatus({ is_active: true, status: 'active' }, { status: 'exhausted' }), 'down')
})

test('dashboard freshness labels do not leak raw backend status values', () => {
  assert.equal(dashboardFreshnessText('not_applicable'), '不适用')
  assert.equal(dashboardFreshnessText('expired'), '已过期')
  assert.equal(dashboardFreshnessText(null), '未同步')
})

test('dashboard sparklines render a visible line for single-point and flat data', () => {
  const single = sparklinePoints([4])
  const flat = sparklinePoints([0, 0, 0])

  assert.match(single, /^0\.0,\d+\.\d+ 96\.0,\d+\.\d+$/)
  assert.match(flat, /^0\.0,\d+\.\d+ 48\.0,\d+\.\d+ 96\.0,\d+\.\d+$/)
})

test('dashboard percent displays stay within valid bounds', () => {
  assert.equal(clampPercent(100.3), 100)
  assert.equal(clampPercent(-2), 0)
  assert.equal(clampPercent(42.6), 42.6)
})
