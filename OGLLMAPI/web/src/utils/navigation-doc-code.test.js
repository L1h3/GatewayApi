import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('侧边栏隐藏订阅相关菜单入口', async () => {
  const source = await read('../views/Layout.vue')

  assert.match(source, /const showSubscriptionNavigation = false/)
  assert.match(source, /v-if="showSubscriptionNavigation" to="\/subscriptions"/)
  assert.match(source, /v-if="showSubscriptionNavigation && \(userStore\.isExternalUser \|\| userStore\.isOrgAdmin \|\| userStore\.isSuperAdmin\)"/)
  assert.match(source, /v-if="userStore\.isExternalUser \|\| userStore\.isOrgAdmin \|\| userStore\.isSuperAdmin"\s+to="\/payment"/)
})

test('媒体任务可复制代码不包含解释性注释', async () => {
  const [capabilityDocs, apiDocs] = await Promise.all([
    read('../components/CapabilityDocs.vue'),
    read('../views/ApiDocs.vue'),
  ])

  assert.doesNotMatch(capabilityDocs, /# 若 task\.result_url/)
  assert.doesNotMatch(apiDocs, /# 如果 task\.result_url/)
  assert.doesNotMatch(apiDocs, /# 成功时：读取/)
  assert.doesNotMatch(apiDocs, /# 从 GET \/v1\/tasks/)
})
