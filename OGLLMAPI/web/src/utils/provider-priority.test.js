import assert from 'node:assert/strict'
import test from 'node:test'

import { moveProviderBinding } from './provider-priority.js'

test('上移绑定后按新顺序重新编号路由优先级', () => {
  const result = moveProviderBinding([
    { id: 'dmx', priority: 0 },
    { id: 'vidu', priority: 1 },
    { id: 'backup', priority: 2 },
  ], 'vidu', -1)

  assert.deepEqual(result.map(item => item.id), ['vidu', 'dmx', 'backup'])
  assert.deepEqual(result.map(item => item.priority), [0, 1, 2])
})

test('第一项上移或最后一项下移时保持原顺序', () => {
  const bindings = [
    { id: 'first', priority: 0 },
    { id: 'last', priority: 1 },
  ]

  assert.deepEqual(moveProviderBinding(bindings, 'first', -1), bindings)
  assert.deepEqual(moveProviderBinding(bindings, 'last', 1), bindings)
})
