import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('系统设置页不再展示或提交站点信息配置', async () => {
  const source = await read('../views/Settings.vue')

  assert.doesNotMatch(source, /站点信息/)
  assert.doesNotMatch(source, /站点名称/)
  assert.doesNotMatch(source, /form\.site_name/)
  assert.doesNotMatch(source, /site_name:\s*form\.site_name/)
})

test('系统设置页提供媒体任务稳定性参数并提交到后端', async () => {
  const source = await read('../views/Settings.vue')

  assert.match(source, /媒体任务稳定性/)
  assert.match(source, /账号运行中任务上限/)
  assert.match(source, /单渠道提交并发/)
  assert.match(source, /HTTP 超时/)
  assert.match(source, /最长等待/)
  assert.match(source, /v-model="form\.media_running_task_limit_user"/)
  assert.match(source, /v-model="form\.media_running_task_limit_org_admin"/)
  assert.match(source, /v-model="form\.media_running_task_limit_super_admin"/)
  assert.match(source, /v-model="form\.media_running_task_limit_org"/)
  assert.match(source, /v-model="form\.media_running_task_limit_platform"/)
  assert.match(source, /v-model="form\.media_submit_concurrency_limit_binding"/)
  assert.match(source, /v-model="form\.media_submit_concurrency_limit_channel"/)
  assert.match(source, /v-model="form\.media_submit_http_timeout_seconds"/)
  assert.match(source, /v-model="form\.media_query_http_timeout_seconds"/)
  assert.match(source, /v-model="form\.media_task_total_timeout_minutes"/)
  assert.match(source, /v-model="form\.media_poll_task_timeout_seconds"/)
  assert.match(source, /v-model="form\.media_poll_batch_size"/)
  assert.match(source, /media_running_task_limit_user:\s*form\.media_running_task_limit_user/)
  assert.match(source, /media_submit_concurrency_limit_channel:\s*form\.media_submit_concurrency_limit_channel/)
  assert.match(source, /media_task_total_timeout_minutes:\s*form\.media_task_total_timeout_minutes/)
})

test('告警通知配置归位到告警中心，系统设置不再重复展示', async () => {
  const [settingsSource, alertCenterSource] = await Promise.all([
    read('../views/Settings.vue'),
    read('../views/AlertCenter.vue'),
  ])

  assert.doesNotMatch(settingsSource, /告警通知/)
  assert.doesNotMatch(settingsSource, /form\.alert_webhook/)
  assert.doesNotMatch(settingsSource, /form\.alert_low_balance/)

  assert.match(alertCenterSource, /getSettings/)
  assert.match(alertCenterSource, /updateSettings/)
  assert.match(alertCenterSource, /alertSettings\.webhookUrl/)
  assert.match(alertCenterSource, /alertSettings\.lowBalanceThreshold/)
  assert.match(alertCenterSource, /组织余额告警阈值/)
})

test('告警中心进入页面时接口失败静默降级', async () => {
  const source = await read('../views/AlertCenter.vue')

  assert.match(source, /getAlertsStatus\(\{ suppressErrorMessage:\s*true \}\)/)
  assert.match(source, /getSettings\(\{ suppressErrorMessage:\s*true \}\)/)
  assert.match(source, /getAlertRules\(\{ suppressErrorMessage:\s*true \}\)/)
})

test('告警中心将余额规则放在规则设置而不是通知设置', async () => {
  const source = await read('../views/AlertCenter.vue')
  const notificationPanel = source.match(/<section v-else class="tab-panel">([\s\S]*?)<div class="notification-history">/)?.[1] || ''
  const rulesPanel = source.match(/<section v-else-if="activeTab === 'rules'" class="tab-panel">([\s\S]*?)<\/section>\n\n    <section v-else/)?.[1] || ''

  assert.doesNotMatch(notificationPanel, /内置余额规则/)
  assert.doesNotMatch(notificationPanel, /组织余额告警阈值/)

  assert.match(rulesPanel, /余额规则/)
  assert.match(rulesPanel, /供应商余额/)
  assert.match(rulesPanel, /组织余额/)
  assert.match(rulesPanel, /普通用户余额/)
  assert.match(source, /alertSettings\.lowBalanceThreshold/)
})

test('告警中心内置余额规则可分别启停组织和普通用户余额告警', async () => {
  const source = await read('../views/AlertCenter.vue')

  assert.match(source, /alertSettings\.lowBalanceEnabled/)
  assert.match(source, /alertSettings\.userLowBalanceEnabled/)
  assert.match(source, /alert_low_balance_enabled:\s*alertSettings\.lowBalanceEnabled/)
  assert.match(source, /alert_user_low_balance_enabled:\s*alertSettings\.userLowBalanceEnabled/)
  assert.match(source, /组织余额告警/)
  assert.match(source, /普通用户余额告警/)
})

test('告警中心自定义规则筛选不混入内置余额规则', async () => {
  const source = await read('../views/AlertCenter.vue')
  const ruleFiltersSource = source.match(/const ruleFilters = computed\(\(\) => \(\[([\s\S]*?)\]\)\)/)?.[1] || ''

  assert.doesNotMatch(ruleFiltersSource, /余额风险/)
  assert.doesNotMatch(ruleFiltersSource, /balance/)
  assert.match(source, /添加自定义规则/)
})

test('告警中心自定义规则操作区只保留分类和新增入口', async () => {
  const source = await read('../views/AlertCenter.vue')
  const customRulesPanel = source.match(/<div class="section-title">自定义规则<\/div>([\s\S]*?)<div class="rule-list"/)?.[1] || ''

  assert.doesNotMatch(customRulesPanel, /搜索规则/)
  assert.doesNotMatch(customRulesPanel, /立即评估/)
  assert.match(customRulesPanel, /class="rule-action-row"/)
  assert.match(customRulesPanel, /class="filter-row custom-rule-filters"/)
  assert.match(customRulesPanel, /添加自定义规则/)
})
