import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('仪表盘按三种角色提供各自的首页定位', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /平台运营驾驶舱/)
  assert.match(source, /组织用量控制台/)
  assert.match(source, /我的接入工作台/)
})

test('仪表盘三种角色首页使用显式双语文案', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /import \{ useI18n \} from 'vue-i18n'/)
  assert.match(source, /function tr\(zh, en\)/)
  assert.match(source, /Platform Operations Cockpit/)
  assert.match(source, /Organization Usage Console/)
  assert.match(source, /My Access Workspace/)
  assert.match(source, /This Week/)
  assert.match(source, /This Month/)
  assert.match(source, /All Time/)
  assert.match(source, /Actual billed amount/)
  assert.match(source, /Current account available keys/)
  assert.match(source, /My Cost Structure/)
  assert.match(source, /Cost Structure/)
  assert.match(source, /Recent Calls/)
  assert.match(source, /Organization Reminders/)
  assert.match(source, /Billing Method Share/)
  assert.match(source, /User Spend Ranking/)
  assert.match(source, /Model Spend Ranking/)
  assert.match(source, /Billing Method Structure/)
  assert.match(source, /Settlement: Balance Deduction/)
  assert.match(source, /Today Pending/)
  assert.match(source, /Service Health/)
  assert.match(source, /from usage logs/)
  assert.doesNotMatch(source, /label: `\$\{userRangeShortLabel\.value\}调用`/)
  assert.doesNotMatch(source, /label: `\$\{userRangeShortLabel\.value\}消费`/)
})

test('仪表盘首页展示完整计费方式结构而不是只突出 Token', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /计费方式结构/)
  assert.match(source, /const orgBillingTitle = computed/)
  assert.match(source, /const userBillingTitle = computed/)
  assert.match(source, /rangeTitle\('计费方式占比', 'Billing Method Share'\)/)
  assert.match(source, /rangeTitle\('我的费用结构', 'My Cost Structure'\)/)
  assert.match(source, /按 Token/)
  assert.match(source, /按次/)
  assert.match(source, /按秒/)

  assert.doesNotMatch(source, /总 TOKEN/)
  assert.doesNotMatch(source, /Token 用量/)
  assert.doesNotMatch(source, /其他计费/)
})

test('仪表盘按秒计费使用平台主题紫色', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /second:\s*'#7c3aed'/)
  assert.doesNotMatch(source, /second:\s*'#f59e0b'/)
})

test('仪表盘计费结构只展示当前有真实数据的计费方式', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /function hasBillingActivity/)
  assert.match(source, /\.filter\(hasBillingActivity\)/)
  assert.doesNotMatch(source, /暂无按量消费/)
  assert.doesNotMatch(source, /暂无按次消费/)
  assert.doesNotMatch(source, /暂无按秒消费/)
  assert.doesNotMatch(source, /暂无占比/)
})

test('超级管理员首页接入真实运营接口而不是页面内假数据', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /getAlertsStatus/)
  assert.match(source, /getReconciliationAnalysis/)
  assert.match(source, /getProfitAnalysis/)
  assert.match(source, /getChannelCostSummary/)
  assert.match(source, /Promise\.allSettled/)
  assert.doesNotMatch(source, /\bmock[A-Za-z0-9_]*\b/i)
})

test('超级管理员首页后台指标按接口返回即时更新并静默降级', async () => {
  const source = await read('../views/Dashboard.vue')
  const loadAdminData = source.slice(
    source.indexOf('async function loadAdminData'),
    source.indexOf('async function loadUserData'),
  )

  assert.match(loadAdminData, /applyRequest/)
  assert.match(loadAdminData, /suppressErrorMessage:\s*true/)
  assert.doesNotMatch(loadAdminData, /Promise\.allSettled/)
  assert.match(source, /const adminCoreLoaded = ref\(false\)/)
  assert.match(source, /function adminDisplayValue/)
})

test('超级管理员首页贴近运营驾驶舱设计结构', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /admin-kpi-grid/)
  assert.match(source, /billing-stack/)
  assert.match(source, /billing-legend-share/)
  assert.match(source, /admin-data-table/)
  assert.match(source, /service-health-list/)
  assert.match(source, /今日待处理/)
  assert.match(source, /总收入/)
  assert.match(source, /渠道成本/)
  assert.match(source, /服务健康/)
  assert.match(source, /供应商余额与状态/)
  assert.match(source, /模型表现/)
  assert.match(source, /结算方式：余额扣费/)
  assert.doesNotMatch(source, /risk-banner/)
  assert.doesNotMatch(source, /<h2>平台走势<\/h2>/)
})

test('超级管理员首页默认展示所有范围，并使用今日、本周、本月、所有统计范围', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.match(source, /const adminRange = ref\('all'\)/)
  assert.match(source, /\{ label: tr\('今日', 'Today'\), value: 'today' \}/)
  assert.match(source, /\{ label: tr\('本周', 'This Week'\), value: 'week' \}/)
  assert.match(source, /\{ label: tr\('本月', 'This Month'\), value: 'month' \}/)
  assert.match(source, /\{ label: tr\('所有', 'All'\), value: 'all' \}/)
  assert.match(source, /function adminStatsParams/)
  assert.match(source, /return dateRangeParams\(adminRange\.value\)/)
  assert.doesNotMatch(source, /\{ label: tr\('7天', '7 days'\), value: 7 \}/)
  assert.doesNotMatch(source, /\{ label: tr\('30天', '30 days'\), value: 30 \}/)
  assert.doesNotMatch(source, /\{ label: tr\('所有时间', 'All Time'\), value: 'all' \}/)
})

test('超级管理员服务健康的媒体任务数来自真实异步任务统计', async () => {
  const source = await read('../views/Dashboard.vue')

  const serviceRows = source.slice(
    source.indexOf('const adminServiceRows'),
    source.indexOf('const adminRiskTableRows'),
  )

  assert.match(serviceRows, /active_media_task_count/)
  assert.match(source, /<svg v-if="row\.points" class="sparkline"/)
  assert.doesNotMatch(serviceRows, /summary\.value\.running_count/)
  assert.doesNotMatch(serviceRows, /sparklinePoints\(\[0, Number\(summary\.value\.active_media_task_count/)
})

test('组织管理员首页贴近组织用量设计稿的信息结构', async () => {
  const source = await read('../views/Dashboard.vue')
  const orgMetricSection = source.slice(
    source.indexOf('const orgMetricCards'),
    source.indexOf('const orgReminderRows'),
  )
  const orgTemplate = source.slice(
    source.indexOf('<template v-else-if="userStore.isOrgAdmin">'),
    source.indexOf('<template v-else>'),
  )

  assert.match(source, /org-overview-card/)
  assert.match(source, /org-kpi-grid/)
  assert.match(source, /org-main-grid/)
  assert.match(source, /org-ranking-grid/)
  assert.match(source, /org-reminder-grid/)
  assert.match(source, /org-reminder-list/)
  assert.match(source, /启用 Key/)
  assert.match(source, /label: tr\('调用次数', 'Calls'\)/)
  assert.match(source, /myStats\.value\?\.total_requests/)
  assert.match(source, /const orgBillingTitle = computed/)
  assert.match(source, /const orgTopUsersTitle = computed/)
  assert.match(source, /const orgTopModelsTitle = computed/)
  assert.match(source, /myStats\.value\?\.top_users/)
  assert.match(source, /myStats\.value\?\.org_reminders/)
  assert.match(source, /计费方式占比/)
  assert.match(source, /按实际计费单位拆分消费金额/)
  assert.match(source, /用户消费排行/)
  assert.match(source, /按消费金额排序，最多显示 5 个用户/)
  assert.match(source, /模型消费排行/)
  assert.match(source, /按消费金额排序，最多显示 5 个模型/)
  assert.match(orgTemplate, /cell-mono org-top-number/)
  assert.match(source, /消费金额/)
  assert.match(source, /<router-link v-if="row.to"/)
  assert.match(source, /to: row\.to \|\| '\/payment'/)
  assert.match(source, /\{ label: tr\('今日', 'Today'\), value: 'today' \}/)
  assert.match(source, /\{ label: tr\('所有', 'All'\), value: 'all' \}/)
  assert.match(source, /const dashboardRange = ref\('all'\)/)
  assert.match(source, /\.org-kpi-grid \{\s*grid-template-columns: repeat\(4, minmax\(0, 1fr\)\);/s)
  assert.doesNotMatch(orgMetricSection, /label: '今日调用'/)
  assert.doesNotMatch(source, /预计可用/)
  assert.doesNotMatch(source, /orgAvailableDays/)
  assert.doesNotMatch(source, /组织余额扣费/)
  assert.doesNotMatch(source, /计费记录/)
  assert.doesNotMatch(source, /org-note/)
  assert.doesNotMatch(source, /平台内部成本/)
  assert.doesNotMatch(source, /消费占比/)
  assert.doesNotMatch(orgTemplate, /模型消费 Top 5/)
  assert.doesNotMatch(orgTemplate, /模型费用结构/)
  assert.doesNotMatch(orgTemplate, /模型消费明细/)
  assert.doesNotMatch(orgTemplate, /org-top-header/)
  assert.doesNotMatch(orgTemplate, /tr\('费用', 'Spend'\)/)
  assert.doesNotMatch(orgTemplate, /tr\('次数', 'Calls'\)/)
  assert.doesNotMatch(orgTemplate, /org-top-track/)
  assert.doesNotMatch(source, /topModelPercent/)
  assert.doesNotMatch(source, /topUserPercent/)
  assert.doesNotMatch(source, /org-model-fee-table/)
  assert.doesNotMatch(source, /orgModelFeeRows/)
  assert.doesNotMatch(source, /orgModelFeeTitle/)
  assert.doesNotMatch(orgTemplate, /计费金额/)
  assert.doesNotMatch(source, /查看用量/)
  assert.doesNotMatch(source, /组织调用趋势/)
  assert.doesNotMatch(source, /组织余额低于 ¥50\.00/)
  assert.doesNotMatch(source, /showBalanceWarning/)
})

test('仪表盘首页不重复左侧菜单入口或暂时隐藏的套餐能力', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.doesNotMatch(source, /快捷入口/)
  assert.doesNotMatch(source, /常用操作/)
  assert.doesNotMatch(source, /快捷动作/)
  assert.doesNotMatch(source, /订阅额度/)
})

test('组织管理员和普通用户首页不展示不需要的状态表格', async () => {
  const source = await read('../views/Dashboard.vue')

  assert.doesNotMatch(source, /API Key 状态/)
  assert.doesNotMatch(source, /最近任务/)
})

test('普通用户首页贴近个人接入工作台设计稿的信息结构', async () => {
  const source = await read('../views/Dashboard.vue')
  const ordinaryTemplate = source.slice(
    source.indexOf('<template v-else>'),
    source.indexOf('</template>', source.indexOf('<template v-else>')),
  )

  assert.match(source, /getUsageList/)
  assert.match(ordinaryTemplate, /user-range-switch/)
  assert.match(ordinaryTemplate, /user-balance-strip/)
  assert.match(ordinaryTemplate, /user-kpi-grid/)
  assert.match(ordinaryTemplate, /user-billing-panel/)
  assert.match(ordinaryTemplate, /user-recent-section/)
  assert.match(ordinaryTemplate, /user-recent-table/)
  assert.match(ordinaryTemplate, /余额、调用、费用与接入入口/)
  assert.match(ordinaryTemplate, /最近调用/)
  assert.match(source, /label: tr\('可用模型', 'Available Models'\)/)
  assert.match(source, /label: tr\('可用 Key', 'Available Keys'\)/)
  assert.match(source, /\{ label: tr\('今日', 'Today'\), value: 'today' \}/)
  assert.match(source, /\{ label: tr\('本周', 'This Week'\), value: 'week' \}/)
  assert.match(source, /\{ label: tr\('本月', 'This Month'\), value: 'month' \}/)
  assert.match(source, /\{ label: tr\('所有', 'All'\), value: 'all' \}/)
  assert.match(source, /available_model_count/)
  assert.match(source, /available_key_count/)
  assert.match(source, /success_rate/)

  assert.doesNotMatch(ordinaryTemplate, /本月调用趋势/)
  assert.doesNotMatch(ordinaryTemplate, /账户信息/)
  assert.doesNotMatch(ordinaryTemplate, /模型消费排行/)
  assert.doesNotMatch(ordinaryTemplate, /user-status-strip/)
  assert.doesNotMatch(ordinaryTemplate, /余额充足/)
  assert.doesNotMatch(ordinaryTemplate, /余额扣费/)
  assert.doesNotMatch(ordinaryTemplate, /最近成功率/)
  assert.doesNotMatch(ordinaryTemplate, /下一步建议/)
  assert.doesNotMatch(source, /const userStatusRows/)
  assert.doesNotMatch(source, /const userNextStepRows/)
  assert.doesNotMatch(source, /label: '最近成功率'/)
})
