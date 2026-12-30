import assert from 'node:assert/strict'
import test from 'node:test'

import {
  USAGE_PERIOD_OPTIONS,
  buildUsageDateParams,
  buildUsageSummaryParams,
  parseUsageDaysParam,
  usagePeriodText,
} from './usage-filters.js'

test('使用记录时间筛选展示自然周期并默认支持全部时间', () => {
  assert.deepEqual(USAGE_PERIOD_OPTIONS.map(item => item.label), ['今日', '本周', '本月', '全部'])
  assert.deepEqual(USAGE_PERIOD_OPTIONS.map(item => item.value), ['today', 'week', 'month', 'all'])

  assert.deepEqual(buildUsageDateParams('all', new Date('2026-08-05T12:00:00.000Z')), {})
  assert.deepEqual(buildUsageSummaryParams('all'), { days: 'all' })
  assert.equal(usagePeriodText('all'), '所有时间')
  assert.equal(usagePeriodText('today'), '今日')
  assert.equal(usagePeriodText('week'), '本周')
  assert.equal(usagePeriodText('month'), '本月')
})

test('使用记录自然周期筛选生成真实起止时间', () => {
  const now = new Date(2026, 7, 5, 12, 0, 0)
  const todayParams = buildUsageDateParams('today', now)
  const weekParams = buildUsageDateParams('week', now)
  const monthParams = buildUsageDateParams('month', now)

  assert.equal(todayParams.end_date, now.toISOString())
  assert.equal(todayParams.start_date, new Date(2026, 7, 5, 0, 0, 0).toISOString())
  assert.equal(weekParams.end_date, now.toISOString())
  assert.equal(weekParams.start_date, new Date(2026, 7, 3, 0, 0, 0).toISOString())
  assert.equal(monthParams.end_date, now.toISOString())
  assert.equal(monthParams.start_date, new Date(2026, 7, 1, 0, 0, 0).toISOString())
  assert.deepEqual(buildUsageSummaryParams('week', now), weekParams)
  assert.equal(parseUsageDaysParam('all'), 'all')
  assert.equal(parseUsageDaysParam('1'), 'today')
  assert.equal(parseUsageDaysParam('7'), 'week')
  assert.equal(parseUsageDaysParam('30'), 'month')
  assert.equal(parseUsageDaysParam('90'), 'all')
})
