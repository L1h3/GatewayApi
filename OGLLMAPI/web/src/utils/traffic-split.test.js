import test from 'node:test'
import assert from 'node:assert/strict'
import {
  effectiveBindingWeight,
  splitPercentages,
  rebalancePercentages,
} from './traffic-split.js'

test('绑定权重优先，未配置时回退渠道权重，再缺省为 1', () => {
  assert.equal(effectiveBindingWeight({ weight: 30, channel_weight: 70 }), 30)
  assert.equal(effectiveBindingWeight({ weight: null, channel_weight: 70 }), 70)
  assert.equal(effectiveBindingWeight({ weight: 0, channel_weight: 0 }), 1)
  assert.equal(effectiveBindingWeight({}), 1)
})

test('比例展示按权重归一化且总和为 100', () => {
  const shares = splitPercentages([
    { id: 'a', weight: 70 },
    { id: 'b', weight: 30 },
  ])
  assert.deepEqual(shares, { a: 70, b: 30 })

  const threes = splitPercentages([
    { id: 'a', weight: 1 },
    { id: 'b', weight: 1 },
    { id: 'c', weight: 1 },
  ])
  assert.deepEqual(Object.values(threes), [34, 33, 33])
  assert.equal(Object.values(threes).reduce((sum, value) => sum + value, 0), 100)
})

test('修改单个比例时其余渠道按现有权重重新分配', () => {
  const rows = [
    { id: 'a', weight: 70 },
    { id: 'b', weight: 30 },
  ]
  assert.deepEqual(rebalancePercentages(rows, 'a', 80), { a: 80, b: 20 })

  const three = rebalancePercentages([
    { id: 'a', weight: 50 },
    { id: 'b', weight: 30 },
    { id: 'c', weight: 20 },
  ], 'a', 50)
  assert.equal(three.a, 50)
  assert.equal(Object.values(three).reduce((sum, value) => sum + value, 0), 100)
  assert.ok(three.b >= 1 && three.c >= 1)
})

test('比例输入会被限制在合法区间且单个渠道固定 100%', () => {
  const rows = [
    { id: 'a', weight: 1 },
    { id: 'b', weight: 1 },
  ]
  assert.deepEqual(rebalancePercentages(rows, 'a', 999), { a: 99, b: 1 })
  assert.deepEqual(rebalancePercentages(rows, 'a', -5), { a: 1, b: 99 })
  assert.deepEqual(rebalancePercentages([{ id: 'only', weight: 1 }], 'only', 999), { only: 100 })
})
