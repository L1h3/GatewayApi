import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

test('供应商管理将余额来源、单位和自建资源状态作为独立配置展示', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /账户余额监控/)
  assert.match(source, /自建资源 \/ 不适用/)
  assert.match(source, /余额维护方式/)
  assert.match(source, /保存并立即同步官方余额/)
  assert.match(source, /余额单位/)
  assert.match(source, /官方 API 自动同步/)
  assert.match(source, /adapter === 'vidu'/)
  assert.match(source, /Vidu 使用当前渠道的 API Key 查询剩余积分/)
  assert.match(source, /formatBalanceBreakdown/)
  assert.match(source, /付费积分/)
  assert.match(source, /测试积分/)
  assert.match(source, /不适用（自建资源）/)
  assert.doesNotMatch(source, /今日消耗:/)
  assert.doesNotMatch(source, /7天消耗:/)
  assert.doesNotMatch(source, /手动: \{\{ formatMoney\(row\.reported_balance\) \}\} \/ 估算/)
})

test('余额监控只保留低余额提醒，余额耗尽由路由自动跳过', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /低余额提醒阈值/)
  assert.match(source, /余额耗尽后会自动跳过该渠道，余额恢复并同步后会自动重新参与路由。/)
  assert.doesNotMatch(source, /危急余额阈值/)
  assert.doesNotMatch(source, /启用余额阈值与路由保护/)
  assert.doesNotMatch(source, /余额耗尽时自动停止路由/)
})
