import assert from 'node:assert/strict'
import test from 'node:test'
import {
  formatChargeText,
  formatCostText,
  formatRunStatsSummary,
  getBillingDisplayPolicy,
} from './billing-display.js'

test('normal users see actual charge instead of hidden internal cost', () => {
  const policy = getBillingDisplayPolicy({ role: 'user' })

  assert.equal(policy.showCost, false)
  assert.equal(formatChargeText(0.2, policy), '扣费 ¥0.200000')
  assert.equal(formatCostText(0, policy), '')
  assert.equal(
    formatRunStatsSummary(
      {
        pricing_mode: 'request',
        billed_requests: 1,
        charge: 0.2,
        cost: 0,
        latency_ms: 12324,
      },
      policy,
    ),
    '1 次 · 扣费 ¥0.200000 · 12324ms',
  )
})

test('super admins can see both platform revenue and internal cost', () => {
  const policy = getBillingDisplayPolicy({ role: 'super_admin' })

  assert.equal(policy.showCost, true)
  assert.equal(formatChargeText(0.2, policy), '收入 ¥0.200000')
  assert.equal(formatCostText(0.158, policy), '成本 ¥0.158000')
  assert.equal(
    formatRunStatsSummary(
      {
        pricing_mode: 'request',
        billed_requests: 1,
        charge: 0.2,
        cost: 0.158,
        latency_ms: 12870,
      },
      policy,
    ),
    '1 次 · 收入 ¥0.200000 · 成本 ¥0.158000 · 12870ms',
  )
})
