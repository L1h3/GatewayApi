<template>
  <div class="dashboard-page">
    <template v-if="dashboardLoading">
      <div class="page-loading-skeleton" aria-busy="true" aria-label="正在加载仪表盘">
        <el-skeleton :rows="3" animated />
        <MetricCardsSkeleton :count="6" />
        <el-skeleton :rows="6" animated />
        <el-skeleton :rows="8" animated />
      </div>
    </template>
    <template v-else-if="userStore.isSuperAdmin">
      <section class="dashboard-head admin-dashboard-head">
        <div class="head-copy">
          <h1>{{ tr('平台运营驾驶舱', 'Platform Operations Cockpit') }}</h1>
          <p>{{ tr('平台健康、经营、供应商与服务风险一览', 'Platform health, business, suppliers, and service risk overview') }}</p>
        </div>
        <div class="head-actions">
          <div class="range-switch" :aria-label="tr('平台统计范围', 'Platform analytics range')">
            <button
              v-for="opt in adminRangeOptions"
              :key="opt.value"
              :class="['range-btn', { active: adminRange === opt.value }]"
              type="button"
              @click="setAdminRange(opt.value)"
            >
              {{ opt.label }}
            </button>
          </div>
          <span class="update-stamp">{{ adminLastUpdatedText }}</span>
        </div>
      </section>

      <section class="admin-kpi-grid">
        <article v-for="card in adminFinanceCards" :key="card.label" class="metric-card admin-kpi-card">
          <span>{{ card.label }}</span>
          <strong :class="{ danger: card.danger }">{{ card.value }}</strong>
          <small>{{ card.meta }}</small>
        </article>
      </section>

      <section class="panel billing-structure-panel">
        <div class="panel-head">
          <div>
            <h2>{{ tr('计费方式结构', 'Billing Method Structure') }}</h2>
            <p>{{ tr('按实际计费单位统计消费', 'Spend grouped by actual billing unit') }}</p>
          </div>
          <span class="settlement-chip">{{ tr('结算方式：余额扣费', 'Settlement: Balance Deduction') }}</span>
        </div>
        <div v-if="adminBillingRows.length" class="billing-structure-body">
          <div class="billing-stack" :aria-label="tr('计费方式占比', 'Billing method share')">
            <div
              v-for="item in adminBillingRows"
              :key="item.unit"
              class="billing-stack-segment"
              :style="{ width: billingSegmentWidth(item), background: item.color }"
            ></div>
          </div>
          <div class="billing-legend-grid">
            <div v-for="item in adminBillingRows" :key="item.unit" class="billing-legend-item">
              <div class="billing-legend-head">
                <span class="legend-dot" :style="{ background: item.color }"></span>
                <strong>{{ item.label }}</strong>
                <span class="billing-legend-share">{{ item.shareText }}</span>
              </div>
              <div class="billing-legend-detail">
                <span>{{ item.detail }} · ¥{{ money(item.charge) }}</span>
              </div>
              <small>{{ tr('成本', 'Cost') }} ¥{{ money(item.cost) }}</small>
            </div>
          </div>
        </div>
        <div v-else class="empty-state">{{ tr('当前范围暂无计费结构数据', 'No billing structure data for this range') }}</div>
      </section>

      <section class="admin-middle-grid">
        <article class="panel admin-table-panel">
          <div class="panel-head">
            <div>
              <h2>{{ tr('今日待处理', 'Today Pending') }}</h2>
              <p>{{ tr('来自告警中心、异常对账与利润分析', 'From alerts, reconciliation, and profit analysis') }}</p>
            </div>
          </div>
          <div class="admin-table-wrap">
            <table v-if="adminRiskTableRows.length" class="admin-data-table">
              <thead>
                <tr>
                  <th>{{ tr('风险事项', 'Risk Item') }}</th>
                  <th>{{ tr('影响', 'Impact') }}</th>
                  <th class="right">{{ tr('操作', 'Action') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in adminRiskTableRows" :key="row.id">
                  <td>
                    <div class="issue-cell">
                      <span :class="['issue-mark', row.tone]"></span>
                      <div>
                        <strong>{{ row.title }}</strong>
                        <small>{{ row.detail }}</small>
                      </div>
                    </div>
                  </td>
                  <td class="danger-text">{{ row.impact }}</td>
                  <td class="right">
                    <router-link :to="row.to" class="table-action">{{ row.action }}</router-link>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty-state">{{ tr('当前没有待处理风险', 'No pending risks') }}</div>
          </div>
        </article>

        <article class="panel admin-table-panel">
          <div class="panel-head">
            <div>
              <h2>{{ tr('服务健康', 'Service Health') }}</h2>
              <p>{{ tr('调用量、错误、延迟与任务状态', 'Requests, errors, latency, and task status') }}</p>
            </div>
          </div>
          <div class="service-health-list">
            <div v-for="row in adminServiceRows" :key="row.label" class="service-health-row">
              <div class="service-health-label">
                <strong>{{ row.label }}</strong>
                <small>{{ row.meta }}</small>
              </div>
              <span class="service-health-value" :class="{ danger: row.danger }">{{ row.value }}</span>
              <svg v-if="row.points" class="sparkline" viewBox="0 0 96 28" preserveAspectRatio="none" aria-hidden="true">
                <polyline :points="row.points" />
              </svg>
            </div>
          </div>
        </article>
      </section>

      <section class="admin-bottom-grid">
        <article class="panel admin-table-panel">
          <div class="panel-head">
            <div>
              <h2>{{ tr('供应商余额与状态', 'Supplier Balances and Status') }}</h2>
              <p>{{ tr('余额、成本与可用状态', 'Balances, costs, and availability') }}</p>
            </div>
          </div>
          <div class="admin-table-wrap admin-channel-table-wrap">
            <table v-if="adminChannelRows.length" class="admin-data-table admin-channel-table">
              <colgroup>
                <col class="admin-channel-col-name" />
                <col class="admin-channel-col-balance" />
                <col class="admin-channel-col-freshness" />
                <col class="admin-channel-col-status" />
                <col class="admin-channel-col-action" />
              </colgroup>
              <thead>
                <tr>
                  <th>{{ tr('供应商', 'Supplier') }}</th>
                  <th class="right">{{ tr('估算余额', 'Estimated Balance') }}</th>
                  <th>{{ tr('数据新鲜度', 'Freshness') }}</th>
                  <th>{{ tr('状态', 'Status') }}</th>
                  <th class="right">{{ tr('操作', 'Action') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in adminChannelRows" :key="row.id">
                  <td><strong class="cell-name" :title="row.name">{{ row.name }}</strong></td>
                  <td class="right cell-mono" :class="{ 'danger-text': row.status !== 'active' }">{{ row.balance }}</td>
                  <td>{{ row.freshness }}</td>
                  <td><span :class="['status-pill', row.status]">{{ row.statusText }}</span></td>
                  <td class="right"><router-link to="/channels" class="table-action">{{ row.status === 'active' ? tr('查看', 'View') : tr('去处理', 'Handle') }}</router-link></td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty-state">{{ tr('暂无供应商数据', 'No supplier data') }}</div>
          </div>
        </article>

        <article class="panel admin-table-panel">
          <div class="panel-head">
            <div>
              <h2>{{ tr('模型表现', 'Model Performance') }}</h2>
              <p>{{ tr('收入、成本与毛利表现', 'Revenue, cost, and gross profit performance') }}</p>
            </div>
          </div>
          <div class="admin-table-wrap">
            <table v-if="adminProfitModelRows.length" class="admin-data-table">
              <thead>
                <tr>
                  <th>{{ tr('模型', 'Model') }}</th>
                  <th class="right">{{ tr('调用次数', 'Calls') }}</th>
                  <th class="right">{{ tr('收入', 'Revenue') }}</th>
                  <th class="right">{{ tr('成本', 'Cost') }}</th>
                  <th class="right">{{ tr('毛利', 'Gross Profit') }}</th>
                  <th class="right">{{ tr('毛利率', 'Gross Margin') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="model in adminProfitModelRows" :key="model.model">
                  <td><strong class="cell-name">{{ model.model }}</strong></td>
                  <td class="right cell-mono">{{ numberText(model.requests) }}</td>
                  <td class="right cell-mono">¥{{ money(model.charge) }}</td>
                  <td class="right cell-mono">¥{{ money(model.cost) }}</td>
                  <td class="right cell-mono" :class="{ 'danger-text': Number(model.profit || 0) < 0 }">¥{{ money(model.profit) }}</td>
                  <td class="right cell-mono" :class="{ 'danger-text': Number(model.profit_rate || 0) < 0 }">{{ Number(model.profit_rate || 0).toFixed(1) }}%</td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty-state">{{ tr('暂无模型利润数据', 'No model profit data') }}</div>
          </div>
        </article>
      </section>
    </template>

    <template v-else-if="userStore.isOrgAdmin">
      <section class="dashboard-head compact-head">
        <div class="head-copy">
          <h1>{{ tr('组织用量控制台', 'Organization Usage Console') }}</h1>
          <p>{{ orgName }} · {{ tr('组织余额、成员与消费概览', 'organization balance, members, and spend overview') }}</p>
        </div>
        <div class="range-switch" :aria-label="tr('组织统计范围', 'Organization analytics range')">
          <button
            v-for="opt in dashboardRangeOptions"
            :key="opt.value"
            :class="['range-btn', { active: dashboardRange === opt.value }]"
            type="button"
            @click="setDashboardRange(opt.value)"
          >
            {{ opt.label }}
          </button>
        </div>
      </section>

      <section class="panel org-overview-card">
        <div class="org-overview-name">
          <strong>{{ orgName }}</strong>
        </div>
        <div class="org-overview-stat">
          <span>{{ tr('组织余额', 'Organization Balance') }}</span>
          <strong>¥{{ money(myStats?.org_balance) }}</strong>
        </div>
        <span :class="['org-reminder-pill', { active: orgReminderRows.length }]">
          {{ reminderCountText(orgReminderRows.length) }}
        </span>
      </section>

      <section class="metric-grid org-kpi-grid">
        <article v-for="card in orgMetricCards" :key="card.label" class="metric-card">
          <span>{{ card.label }}</span>
          <strong>{{ card.value }}</strong>
          <small>{{ card.meta }}</small>
        </article>
      </section>

      <section class="org-main-grid">
        <article class="panel org-billing-panel">
          <div class="panel-head">
            <div>
              <h2>{{ orgBillingTitle }}</h2>
              <p>{{ tr('按实际计费单位拆分消费金额', 'Spend split by actual billing unit') }}</p>
            </div>
          </div>
          <div v-if="orgBillingRows.length" class="org-billing-body">
            <div class="billing-stack" :aria-label="tr('组织计费方式占比', 'Organization billing method share')">
              <div
                v-for="item in orgBillingRows"
                :key="item.unit"
                class="billing-stack-segment"
                :style="{ width: billingSegmentWidth(item), background: item.color }"
              ></div>
            </div>
            <div class="org-billing-list">
              <div v-for="item in orgBillingRows" :key="item.unit" class="org-billing-row">
                <div class="org-billing-label">
                  <span class="legend-dot" :style="{ background: item.color }"></span>
                  <strong>{{ item.label }}</strong>
                </div>
                <span class="cell-mono">¥{{ money(item.charge) }}</span>
                <span class="cell-mono muted">{{ item.shareText }}</span>
              </div>
            </div>
          </div>
          <div v-else class="empty-state">{{ noBillingText }}</div>
        </article>
      </section>

      <section class="org-ranking-grid">
        <article class="panel org-top-panel">
          <div class="panel-head">
            <div>
              <h2>{{ orgTopUsersTitle }}</h2>
              <p>{{ tr('按消费金额排序，最多显示 5 个用户', 'Ranked by spend, showing up to 5 users') }}</p>
            </div>
          </div>
          <div v-if="orgTopUserRows.length" class="org-top-list">
            <div v-for="item in orgTopUserRows" :key="item.user_id || item.username" class="org-top-row">
              <span class="org-top-name" :title="item.username">{{ item.username }}</span>
              <span class="cell-mono org-top-number">¥{{ money(item.charge) }}</span>
              <span class="cell-mono org-top-number">{{ countText(item.requests, '次', 'call') }}</span>
            </div>
          </div>
          <div v-else class="empty-state">{{ tr('暂无用户消费数据', 'No user spend data') }}</div>
        </article>

        <article class="panel org-top-panel">
          <div class="panel-head">
            <div>
              <h2>{{ orgTopModelsTitle }}</h2>
              <p>{{ tr('按消费金额排序，最多显示 5 个模型', 'Ranked by spend, showing up to 5 models') }}</p>
            </div>
          </div>
          <div v-if="orgTopModelRows.length" class="org-top-list">
            <div v-for="model in orgTopModelRows" :key="model.model" class="org-top-row">
              <span class="org-top-name" :title="model.model">{{ model.model }}</span>
              <span class="cell-mono org-top-number">¥{{ money(model.charge) }}</span>
              <span class="cell-mono org-top-number">{{ countText(model.requests, '次', 'call') }}</span>
            </div>
          </div>
          <div v-else class="empty-state">{{ tr('暂无模型消费数据', 'No model spend data') }}</div>
        </article>
      </section>

      <section class="org-reminder-grid">
        <article class="panel">
          <div class="panel-head">
            <div>
              <h2>{{ tr('组织提醒', 'Organization Reminders') }}</h2>
            </div>
          </div>
          <div v-if="orgReminderRows.length" class="org-reminder-list">
            <div v-for="row in orgReminderRows" :key="row.title" class="org-reminder-row">
              <span :class="['reminder-level', row.tone]">{{ row.level }}</span>
              <strong>{{ row.title }}</strong>
              <router-link v-if="row.to" :to="row.to" class="org-reminder-action">{{ row.action }}</router-link>
              <span v-else>{{ row.action }}</span>
            </div>
          </div>
          <div v-else class="empty-state">{{ tr('当前没有组织提醒', 'No organization reminders') }}</div>
        </article>
      </section>

    </template>

    <template v-else>
      <section class="dashboard-head compact-head user-dashboard-head">
        <div class="head-copy">
          <h1>{{ tr('我的接入工作台', 'My Access Workspace') }}</h1>
          <p>{{ tr('余额、调用、费用与接入入口', 'Balance, calls, costs, and access entry points') }}</p>
        </div>
        <div class="range-switch user-range-switch" :aria-label="tr('个人统计范围', 'Personal analytics range')">
          <button
            v-for="opt in dashboardRangeOptions"
            :key="opt.value"
            :class="['range-btn', { active: dashboardRange === opt.value }]"
            type="button"
            @click="setDashboardRange(opt.value)"
          >
            {{ opt.label }}
          </button>
        </div>
      </section>

      <section class="panel user-balance-strip">
        <div class="user-balance-primary">
          <span>{{ tr('账户余额', 'Account Balance') }}</span>
          <strong>¥{{ money(myStats?.balance) }}</strong>
        </div>
        <router-link to="/payment" class="primary-link-button">{{ tr('去充值', 'Top Up') }}</router-link>
      </section>

      <section class="metric-grid user-kpi-grid">
        <article v-for="card in userMetricCards" :key="card.label" class="metric-card">
          <span>{{ card.label }}</span>
          <strong :class="{ danger: card.danger }">{{ card.value }}</strong>
          <small>{{ card.meta }}</small>
        </article>
      </section>

      <section class="panel user-billing-panel">
        <div class="panel-head">
          <div>
            <h2>{{ userBillingTitle }}</h2>
            <p>{{ tr('按 Token、按次、按秒分开看', 'Split by token, request, and second billing') }}</p>
          </div>
        </div>
        <div v-if="userBillingRows.length" class="user-billing-body">
          <div class="user-billing-summary-row">
            <div v-for="item in userBillingRows" :key="item.unit" class="user-billing-summary-item">
              <div class="user-billing-head">
                <span class="legend-dot" :style="{ background: item.color }"></span>
                <strong>{{ item.label }}</strong>
              </div>
              <div class="user-billing-values">
                <strong>¥{{ money(item.charge) }}</strong>
                <span>{{ item.shareText }}</span>
              </div>
              <div class="user-billing-meta">
                <span>{{ item.detail }}</span>
              </div>
            </div>
          </div>
          <div class="billing-stack user-billing-stack" :aria-label="tr('个人费用结构占比', 'Personal cost structure share')">
            <div
              v-for="item in userBillingRows"
              :key="item.unit"
              class="billing-stack-segment"
              :style="{ width: billingSegmentWidth(item), background: item.color }"
            ></div>
          </div>
        </div>
        <div v-else class="empty-state">{{ noBillingText }}</div>
      </section>

      <section class="user-recent-section">
        <article class="panel user-recent-panel">
          <div class="panel-head">
            <div>
              <h2>{{ tr('最近调用', 'Recent Calls') }}</h2>
            </div>
          </div>
          <div class="admin-table-wrap">
            <table v-if="recentUsageLogs.length" class="admin-data-table user-recent-table">
              <thead>
                <tr>
                  <th>{{ tr('模型', 'Model') }}</th>
                  <th>{{ tr('状态', 'Status') }}</th>
                  <th>{{ tr('计费模式', 'Billing Mode') }}</th>
                  <th class="right">{{ tr('费用', 'Cost') }}</th>
                  <th class="right">{{ tr('时间', 'Time') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in recentUsageLogs" :key="row.id">
                  <td><strong class="cell-name">{{ row.model || '-' }}</strong></td>
                  <td><span :class="['status-pill', recentStatusClass(row.status)]">{{ recentStatusText(row.status) }}</span></td>
                  <td>{{ recentBillingModeText(row) }}</td>
                  <td class="right cell-mono">¥{{ money(row.charge) }}</td>
                  <td class="right cell-mono">{{ recentTimeText(row.created_at) }}</td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty-state">{{ tr('暂无最近调用', 'No recent calls') }}</div>
          </div>
        </article>
      </section>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import MetricCardsSkeleton from '../components/MetricCardsSkeleton.vue'
import {
  getAlertsStatus,
  getChannelCostSummary,
  getChannels,
  getMyStats,
  getProfitAnalysis,
  getReconciliationAnalysis,
  getUsageByModel,
  getUsageList,
  getUsageSummary,
  getUsageTrend,
} from '../api'
import {
  clampPercent,
  dashboardChannelStatus,
  dashboardFreshnessText,
  formatDashboardBalance,
  sparklinePoints,
} from '../utils/dashboard-formatters'
import { formatServerDateTime } from '../utils/datetime'
import { useUserStore } from '../stores/user'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

use([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

const userStore = useUserStore()
const { locale } = useI18n()
const isZh = computed(() => locale.value === 'zh')

function tr(zh, en) {
  return isZh.value ? zh : en
}

const adminRangeOptions = computed(() => [
  { label: tr('今日', 'Today'), value: 'today' },
  { label: tr('本周', 'This Week'), value: 'week' },
  { label: tr('本月', 'This Month'), value: 'month' },
  { label: tr('所有', 'All'), value: 'all' },
])
const dashboardRangeOptions = computed(() => [
  { label: tr('今日', 'Today'), value: 'today' },
  { label: tr('本周', 'This Week'), value: 'week' },
  { label: tr('本月', 'This Month'), value: 'month' },
  { label: tr('所有', 'All'), value: 'all' },
])
const billingColors = {
  token: '#5b7cfa',
  request: '#14b8a6',
  second: '#7c3aed',
}
const rankColors = ['#5b7cfa', '#14b8a6', '#f59e0b', '#8b5cf6', '#64748b', '#94a3b8']

const adminRange = ref('all')
const dashboardRange = ref('all')
const summary = ref({
  total_requests: 0,
  total_tokens: 0,
  total_cost: 0,
  total_charge: 0,
  success_count: 0,
  failed_count: 0,
  running_count: 0,
  active_media_task_count: 0,
  success_rate: 0,
  avg_latency_ms: 0,
  billing_breakdown: [],
  period: '',
})
const modelStats = ref([])
const channels = ref([])
const trend = ref([])
const myStats = ref(null)
const recentUsageLogs = ref([])
const alertsStatus = ref({
  alerts: [],
  summary: { total: 0, error: 0, warning: 0 },
  down_channels: [],
  channel_balance_alerts: [],
  low_balance_orgs: [],
  low_balance_users: [],
})
const reconciliationAnalysis = ref({
  summary: {
    total_issues: 0,
    failed_task_charge_pending_refund: 0,
    failed_task_cost_not_reversed: 0,
    unprofitable_requests: 0,
  },
  failed_task_charge_pending_refund: [],
  failed_task_cost_not_reversed: [],
  unprofitable_requests: [],
})
const profitAnalysis = ref({
  summary: null,
  by_model: [],
  by_org: [],
  by_channel: [],
  trend: [],
})
const channelCostSummary = ref([])
const lastLoadedMode = ref('')
const dashboardLoading = ref(true)
const lastUpdatedAt = ref(null)
const adminCoreLoaded = ref(false)
let adminLoadSequence = 0

const dashboardMode = computed(() => {
  if (!userStore.user) return 'unknown'
  if (userStore.isSuperAdmin) return 'admin'
  if (userStore.isOrgAdmin) return 'org'
  return 'user'
})

const adminRangeLabel = computed(() => adminRangeOptions.value.find(opt => opt.value === adminRange.value)?.label || tr('本周', 'This Week'))
const dashboardRangeLabel = computed(() => ({
  today: tr('今日', 'Today'),
  week: tr('本周', 'This Week'),
  month: tr('本月', 'This Month'),
  all: tr('全部时间', 'All Time'),
})[dashboardRange.value] || tr('本月', 'This Month'))
const dashboardRangeShortLabel = computed(() => ({
  today: tr('今日', 'Today'),
  week: tr('本周', 'This Week'),
  month: tr('本月', 'This Month'),
  all: tr('全部', 'All'),
})[dashboardRange.value] || tr('本月', 'This Month'))
const orgBillingTitle = computed(() => rangeTitle('计费方式占比', 'Billing Method Share'))
const orgTopUsersTitle = computed(() => rangeTitle('用户消费排行', 'User Spend Ranking'))
const orgTopModelsTitle = computed(() => rangeTitle('模型消费排行', 'Model Spend Ranking'))
const userBillingTitle = computed(() => rangeTitle('我的费用结构', 'My Cost Structure'))
const noBillingText = computed(() => (
  isZh.value
    ? `${dashboardRangeLabel.value}暂无计费方式数据`
    : `No billing method data for ${dashboardRangeLabel.value}`
))

const adminTotalCharge = computed(() => {
  const profitSummary = profitAnalysis.value.summary
  return Number(profitSummary ? profitSummary.total_charge || 0 : summary.value.total_charge || 0)
})
const adminTotalCost = computed(() => {
  const profitSummary = profitAnalysis.value.summary
  return Number(profitSummary ? profitSummary.total_cost || 0 : summary.value.total_cost || 0)
})
const adminTotalProfit = computed(() => {
  const profitSummary = profitAnalysis.value.summary
  return Number(profitSummary ? profitSummary.total_profit || 0 : adminTotalCharge.value - adminTotalCost.value)
})
const adminProfitRateText = computed(() => {
  const rate = profitAnalysis.value.summary?.profit_rate
  if (rate !== undefined && rate !== null) return `${Number(rate || 0).toFixed(1)}%`
  if (adminTotalCharge.value <= 0) return '0.0%'
  return `${((adminTotalProfit.value / adminTotalCharge.value) * 100).toFixed(1)}%`
})
const adminFinanceCards = computed(() => [
  {
    label: tr('总收入', 'Total Revenue'),
    value: adminDisplayValue(`¥${money(adminTotalCharge.value)}`),
    meta: adminDisplayMeta(adminRangeLabel.value),
  },
  {
    label: tr('渠道成本', 'Channel Cost'),
    value: adminDisplayValue(`¥${money(adminTotalCost.value)}`),
    meta: adminDisplayMeta(tr('来自供应商成本汇总', 'From supplier cost totals')),
  },
  {
    label: tr('毛利', 'Gross Profit'),
    value: adminDisplayValue(`¥${money(adminTotalProfit.value)}`),
    meta: adminDisplayMeta(tr('收入 - 成本', 'Revenue - Cost')),
    danger: adminCoreLoaded.value && adminTotalProfit.value < 0,
  },
  {
    label: tr('毛利率', 'Gross Margin'),
    value: adminDisplayValue(adminProfitRateText.value),
    meta: adminDisplayMeta(tr('来自利润分析', 'From profit analysis')),
    danger: adminCoreLoaded.value && adminTotalProfit.value < 0,
  },
  {
    label: tr('成功率', 'Success Rate'),
    value: adminDisplayValue(ratioText(summary.value.success_rate)),
    meta: adminDisplayMeta(isZh.value
      ? `${numberText(summary.value.success_count)} 成功 / ${numberText(summary.value.failed_count)} 失败`
      : `${numberText(summary.value.success_count)} success / ${numberText(summary.value.failed_count)} failed`),
  },
])

const adminLastUpdatedText = computed(() => {
  if (!lastUpdatedAt.value) return tr('等待更新', 'Waiting for update')
  return isZh.value
    ? `${pad2(lastUpdatedAt.value.getHours())}:${pad2(lastUpdatedAt.value.getMinutes())} 更新`
    : `Updated ${pad2(lastUpdatedAt.value.getHours())}:${pad2(lastUpdatedAt.value.getMinutes())}`
})

const adminServiceRows = computed(() => {
  const completed = Number(summary.value.success_count || 0) + Number(summary.value.failed_count || 0)
  const errorRate = completed > 0 ? Number(summary.value.failed_count || 0) / completed : 0
  const requestsTrend = trend.value.map(row => Number(row.requests || 0))
  const latencyTrend = trend.value.map(row => Number(row.avg_ttft_ms || 0))
  const chargeTrend = trend.value.map(row => Number(row.charge || 0))
  return [
    {
      label: tr('请求数', 'Requests'),
      value: adminDisplayValue(numberText(summary.value.total_requests)),
      meta: adminDisplayMeta(adminRangeLabel.value),
      points: sparklinePoints(requestsTrend),
    },
    {
      label: tr('错误率', 'Error Rate'),
      value: adminDisplayValue(`${(errorRate * 100).toFixed(2)}%`),
      meta: adminDisplayMeta(isZh.value
        ? `${numberText(summary.value.failed_count)} 个失败请求`
        : `${numberText(summary.value.failed_count)} failed requests`),
      danger: adminCoreLoaded.value && errorRate > 0.02,
      points: sparklinePoints(chargeTrend),
    },
    {
      label: tr('平均延迟', 'Average Latency'),
      value: adminDisplayValue(latencyText(summary.value.avg_latency_ms || summary.value.avg_ttft_ms)),
      meta: adminDisplayMeta(tr('来自调用日志', 'from usage logs')),
      points: sparklinePoints(latencyTrend),
    },
    {
      label: tr('媒体任务进行中', 'Media Tasks Running'),
      value: adminDisplayValue(numberText(summary.value.active_media_task_count)),
      meta: adminDisplayMeta(tr('当前运行或排队', 'currently running or queued')),
      danger: adminCoreLoaded.value && Number(summary.value.active_media_task_count || 0) > 0,
      points: '',
    },
  ]
})

const adminRiskTableRows = computed(() => adminRiskQueue.value)

const adminBillingRows = computed(() => normalizeBillingRows(summary.value.billing_breakdown || [], true))
const orgBillingRows = computed(() => normalizeBillingRows(myStats.value?.billing_breakdown || [], false))
const userBillingRows = computed(() => normalizeBillingRows(myStats.value?.billing_breakdown || [], false))
const channelCostMap = computed(() => new Map((channelCostSummary.value || []).map(row => [row.channel_id, row])))
const channelBalanceAlertMap = computed(() => new Map((alertsStatus.value.channel_balance_alerts || []).map(row => [row.id, row])))

const adminChannelRows = computed(() => channels.value.slice(0, 6).map(ch => ({
  ...adminChannelRow(ch),
})))

const adminRiskQueue = computed(() => {
  const rows = []
  const alerts = alertsStatus.value.alerts || []
  alerts.slice(0, 3).forEach(alert => {
    rows.push({
      id: `alert-${alert.id || alert.title}`,
      title: alert.title || tr('告警事件', 'Alert Event'),
      detail: alert.detail || alert.resource_name || tr('告警中心事件', 'Alert center event'),
      impact: alert.level === 'error' ? tr('高优先级', 'High Priority') : tr('需关注', 'Needs Attention'),
      tone: alert.level === 'error' ? 'down' : 'degraded',
      to: '/alerts',
      action: tr('查看告警', 'View Alerts'),
    })
  })

  const reconciliation = reconciliationAnalysis.value.summary || {}
  const refundIssues = Number(reconciliation.failed_task_charge_pending_refund || 0)
  if (refundIssues > 0) {
    rows.push({
      id: 'reconciliation-refund',
      title: tr('失败任务已扣费未退款', 'Failed tasks charged but not refunded'),
      detail: isZh.value
        ? `${refundIssues.toLocaleString()} 条失败任务收费异常`
        : `${refundIssues.toLocaleString()} failed task charge anomalies`,
      impact: tr('影响用户余额', 'Affects user balances'),
      tone: 'degraded',
      to: '/reconciliation',
      action: tr('处理退款', 'Process Refunds'),
    })
  }

  const costIssues = Number(reconciliation.failed_task_cost_not_reversed || 0)
  if (costIssues > 0) {
    rows.push({
      id: 'reconciliation-cost',
      title: tr('供应商未给平台退款', 'Supplier cost not reversed'),
      detail: isZh.value
        ? `${costIssues.toLocaleString()} 条供应商成本异常`
        : `${costIssues.toLocaleString()} supplier cost anomalies`,
      impact: tr('影响平台毛利', 'Affects platform gross profit'),
      tone: 'degraded',
      to: '/reconciliation',
      action: tr('查看对账', 'View Reconciliation'),
    })
  }

  const lossIssues = Number(reconciliation.unprofitable_requests || 0)
  if (lossIssues > 0) {
    rows.push({
      id: 'reconciliation-profit',
      title: tr('亏本请求', 'Loss-making requests'),
      detail: isZh.value
        ? `${lossIssues.toLocaleString()} 条请求成本高于收入`
        : `${lossIssues.toLocaleString()} requests cost more than revenue`,
      impact: tr('影响利润率', 'Affects margin'),
      tone: 'down',
      to: '/alerts',
      action: tr('查看告警', 'View Alerts'),
    })
  }

  return rows.slice(0, 6)
})

const adminProfitModelRows = computed(() => (profitAnalysis.value.by_model || []).slice(0, 6))
const adminProfitOrgRows = computed(() => (profitAnalysis.value.by_org || []).slice(0, 6))

const orgName = computed(() => userStore.user?.org_name || tr('当前组织', 'Current Organization'))
const orgMetricCards = computed(() => [
  {
    label: tr('消费金额', 'Spend Amount'),
    value: `¥${money(myStats.value?.total_charge)}`,
    meta: dashboardRangeLabel.value,
  },
  {
    label: tr('调用次数', 'Calls'),
    value: countText(myStats.value?.total_requests, '次', 'call'),
    meta: dashboardRangeLabel.value,
  },
  {
    label: tr('成员', 'Members'),
    value: countText(myStats.value?.org_member_count, '人', 'member'),
    meta: tr('启用成员数', 'Active members'),
  },
  {
    label: tr('启用 Key', 'Enabled Keys'),
    value: countText(myStats.value?.active_key_count, '个', 'key'),
    meta: tr('组织内可用密钥', 'Available keys in organization'),
  },
])
const orgReminderRows = computed(() => {
  return (myStats.value?.org_reminders || []).slice(0, 3).map(row => {
    if (row.type === 'org_low_balance') {
      return {
        level: tr('高', 'High'),
        tone: row.tone || 'high',
        title: isZh.value
          ? `组织余额低于 ¥${money(row.threshold)}`
          : `Organization balance below ¥${money(row.threshold)}`,
        action: tr('去充值', 'Top Up'),
        to: row.to || '/payment',
      }
    }
    return {
      level: tr('中', 'Medium'),
      tone: row.tone || 'medium',
      title: row.title || tr('组织提醒', 'Organization reminder'),
      action: row.action || tr('查看', 'View'),
      to: row.to,
    }
  })
})
const orgTopUserRows = computed(() => (myStats.value?.top_users || []).slice(0, 5))
const orgTopModelRows = computed(() => (myStats.value?.top_models || []).slice(0, 5))

const userAvailableModelCount = computed(() => Number(myStats.value?.available_model_count || 0))
const userAvailableKeyCount = computed(() => Number(myStats.value?.available_key_count || myStats.value?.user_active_key_count || 0))
const userMetricCards = computed(() => [
  {
    label: rangeMetricLabel('调用', 'Calls'),
    value: countText(myStats.value?.total_requests, '次', 'call'),
    meta: dashboardRangeLabel.value,
  },
  {
    label: rangeMetricLabel('消费', 'Spend'),
    value: `¥${money(myStats.value?.total_charge)}`,
    meta: tr('按实际计费金额', 'Actual billed amount'),
  },
  {
    label: tr('可用模型', 'Available Models'),
    value: countText(userAvailableModelCount.value, '个', 'model'),
    meta: tr('已发布模型', 'Published models'),
  },
  {
    label: tr('可用 Key', 'Available Keys'),
    value: countText(userAvailableKeyCount.value, '个', 'key'),
    meta: tr('当前账号可用密钥', 'Current account available keys'),
    danger: userAvailableKeyCount.value <= 0,
  },
])

const accountRows = computed(() => [
  { label: tr('用户名', 'Username'), value: userStore.user?.username || '-' },
  { label: tr('角色', 'Role'), value: roleLabel(userStore.user?.role) },
  { label: tr('所属组织', 'Organization'), value: userStore.user?.org_name || '-' },
  { label: tr('邮箱', 'Email'), value: userStore.user?.email || '-' },
])

const orgInfoRows = computed(() => [
  { label: tr('组织名称', 'Organization Name'), value: userStore.user?.org_name || '-' },
  { label: tr('组织余额', 'Organization Balance'), value: `¥${money(myStats.value?.org_balance)}` },
  { label: tr('个人余额', 'Personal Balance'), value: `¥${money(myStats.value?.balance)}` },
  { label: tr('启用成员', 'Active Members'), value: numberText(myStats.value?.org_member_count) },
])

const adminTrendChart = computed(() => makeTrendChart({
  rows: trend.value,
  series: [
    { name: tr('请求数', 'Requests'), field: 'requests', type: 'bar', color: '#5b7cfa', axis: 0 },
    { name: tr('收入', 'Revenue'), field: 'charge', type: 'line', color: '#14b8a6', axis: 1 },
    { name: tr('成本', 'Cost'), field: 'cost', type: 'line', color: '#f59e0b', axis: 1 },
  ],
}))

const userTrendChart = computed(() => makeTrendChart({
  rows: myStats.value?.daily_trend || [],
  series: [
    { name: tr('请求数', 'Requests'), field: 'requests', type: 'bar', color: '#5b7cfa', axis: 0 },
    { name: tr('消费', 'Spend'), field: 'cost', type: 'line', color: '#14b8a6', axis: 1 },
  ],
}))

function normalizeBillingRows(rows, includeCost) {
  const byUnit = new Map((rows || []).map(row => [row.unit, row]))
  const fallback = [
    { unit: 'token', label: tr('按 Token', 'Per Token') },
    { unit: 'request', label: tr('按次', 'Per Request') },
    { unit: 'second', label: tr('按秒', 'Per Second') },
  ]
  const totalCharge = fallback.reduce((sum, item) => sum + Number(byUnit.get(item.unit)?.charge || 0), 0)

  return fallback.map(item => {
    const raw = byUnit.get(item.unit) || {}
    const charge = Number(raw.charge || 0)
    const share = clampPercent(raw.share ?? (totalCharge > 0 ? (charge / totalCharge) * 100 : 0))
    return {
      ...item,
      color: billingColors[item.unit],
      records: Number(raw.records || 0),
      tokens: Number(raw.tokens || 0),
      billed_requests: Number(raw.billed_requests || 0),
      billed_seconds: Number(raw.billed_seconds || 0),
      charge,
      cost: includeCost ? Number(raw.cost || 0) : 0,
      share,
      shareText: `${share.toFixed(1)}%`,
      detail: billingDetail(item.unit, raw),
    }
  }).filter(hasBillingActivity)
}

function hasBillingActivity(row) {
  return Number(row.records || 0) > 0
    || Number(row.charge || 0) > 0
    || Number(row.tokens || 0) > 0
    || Number(row.billed_requests || 0) > 0
    || Number(row.billed_seconds || 0) > 0
}

function billingDetail(unit, row) {
  if (unit === 'token') {
    const tokens = Number(row?.tokens || 0)
    return `${formatNumber(tokens)} tokens`
  }
  if (unit === 'request') {
    const requests = Number(row?.billed_requests || 0)
    return countText(requests, '次', 'request')
  }
  const seconds = Number(row?.billed_seconds || 0)
  return countText(seconds, '秒', 'second')
}

function recentBillingModeText(row) {
  const mode = String(row?.pricing_mode_snapshot || '').toLowerCase()
  const unit = String(row?.billing_unit || '').toLowerCase()
  if (mode === 'tiered_second') return tr('阶梯按秒', 'Tiered Per Second')
  if (mode === 'second' || unit === 'second' || Number(row?.billed_seconds || 0) > 0) return tr('按秒', 'Per Second')
  if (mode === 'request' || unit === 'request' || Number(row?.billed_requests || 0) > 0) return tr('按次', 'Per Request')
  return tr('按 Token', 'Per Token')
}

function recentStatusText(status) {
  if (status === 'success') return tr('成功', 'Success')
  if (status === 'running') return tr('进行中', 'Running')
  if (status === 'timeout') return tr('超时', 'Timeout')
  return tr('失败', 'Failed')
}

function recentStatusClass(status) {
  if (status === 'success') return 'active'
  if (status === 'running') return 'degraded'
  return 'down'
}

function recentTimeText(value) {
  return formatServerDateTime(value) || '--'
}

function makeTrendChart({ rows, series }) {
  const dates = (rows || []).map(item => shortDate(item.date))
  return {
    color: series.map(item => item.color),
    grid: { left: 34, right: 34, top: 28, bottom: 28 },
    legend: {
      top: 0,
      right: 0,
      itemWidth: 10,
      itemHeight: 8,
      textStyle: { color: '#64748b', fontSize: 11 },
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#fff',
      borderColor: '#e5e7eb',
      borderWidth: 1,
      textStyle: { color: '#111827', fontSize: 12 },
    },
    xAxis: {
      type: 'category',
      data: dates,
      axisLine: { lineStyle: { color: '#e5e7eb' } },
      axisTick: { show: false },
      axisLabel: { color: '#94a3b8', fontSize: 11 },
    },
    yAxis: [
      {
        type: 'value',
        min: 0,
        axisLabel: { color: '#94a3b8', fontSize: 11 },
        splitLine: { lineStyle: { color: '#f1f5f9' } },
      },
      {
        type: 'value',
        min: 0,
        axisLabel: { color: '#94a3b8', fontSize: 11 },
        splitLine: { show: false },
      },
    ],
    series: series.map(item => ({
      name: item.name,
      type: item.type,
      yAxisIndex: item.axis || 0,
      data: (rows || []).map(row => Number(row[item.field] || 0)),
      smooth: item.type === 'line',
      symbol: 'circle',
      symbolSize: 5,
      showSymbol: (rows || []).length <= 8,
      barWidth: item.type === 'bar' ? 14 : undefined,
      itemStyle: {
        color: item.color,
        borderRadius: item.type === 'bar' ? [4, 4, 0, 0] : 0,
      },
      lineStyle: { width: 2, color: item.color },
    })),
  }
}

function billingBarWidth(item) {
  const share = Number(item.share || 0)
  if (share <= 0) return '0%'
  return `${Math.max(share, 4).toFixed(1)}%`
}

function billingSegmentWidth(item) {
  const share = Number(item.share || 0)
  return `${Math.max(share, 0).toFixed(1)}%`
}

function setAdminRange(value) {
  adminRange.value = value
  loadAdminData()
}

function adminStatsParams() {
  return dateRangeParams(adminRange.value)
}

function setDashboardRange(value) {
  dashboardRange.value = value
  loadUserData()
}

function dashboardStatsParams() {
  return dateRangeParams(dashboardRange.value)
}

function dateRangeParams(range) {
  if (range === 'all') return { days: 'all' }
  const today = startOfDay()
  let start = today
  let end = addDays(today, 1)

  if (range === 'week') {
    start = startOfWeek()
  } else if (range === 'month') {
    start = startOfMonth()
  }

  return {
    start_date: `${formatDateValue(start)}T00:00:00`,
    end_date: `${formatDateValue(end)}T00:00:00`,
  }
}

async function loadAdminData() {
  const params = adminStatsParams()
  const loadId = ++adminLoadSequence
  const isCurrentLoad = () => loadId === adminLoadSequence
  const quietRequest = () => ({ suppressErrorMessage: true })
  const tasks = [
    applyRequest(getUsageSummary(params, quietRequest()), value => {
      summary.value = value
      adminCoreLoaded.value = true
    }, 'admin summary', isCurrentLoad),
    applyRequest(getUsageByModel(params, quietRequest()), value => { modelStats.value = value || [] }, 'admin models', isCurrentLoad),
    applyRequest(getUsageTrend(params, quietRequest()), value => { trend.value = value || [] }, 'admin trend', isCurrentLoad),
    applyRequest(getChannels(quietRequest()), value => { channels.value = value || [] }, 'admin channels', isCurrentLoad),
    applyRequest(getAlertsStatus(quietRequest()), value => { alertsStatus.value = normalizeAlertsStatus(value) }, 'admin alerts', isCurrentLoad),
    applyRequest(getReconciliationAnalysis(params, quietRequest()), value => { reconciliationAnalysis.value = normalizeReconciliation(value) }, 'admin reconciliation', isCurrentLoad),
    applyRequest(getProfitAnalysis(params, quietRequest()), value => {
      profitAnalysis.value = normalizeProfitAnalysis(value)
      adminCoreLoaded.value = true
    }, 'admin profit', isCurrentLoad),
    applyRequest(getChannelCostSummary(params, quietRequest()), value => { channelCostSummary.value = value || [] }, 'admin channel costs', isCurrentLoad),
  ]

  await Promise.all(tasks)
  if (isCurrentLoad()) {
    lastUpdatedAt.value = new Date()
  }
}

async function applyRequest(promise, onValue, label, shouldApply = () => true) {
  try {
    const value = await promise
    if (shouldApply()) onValue(value)
  } catch (error) {
    console.warn(`Failed to load ${label}:`, error)
  }
}

function adminDisplayValue(value) {
  return adminCoreLoaded.value ? value : '--'
}

function adminDisplayMeta(value) {
  return adminCoreLoaded.value ? value : tr('加载中', 'Loading')
}

async function loadUserData() {
  try {
    const params = dashboardStatsParams()
    if (dashboardMode.value === 'user') {
      const [statsResult, recentResult] = await Promise.allSettled([
        getMyStats(params),
        getUsageList({ ...params, page: 1, page_size: 5 }),
      ])
      applySettled(statsResult, value => { myStats.value = value }, 'user dashboard stats')
      applySettled(recentResult, value => { recentUsageLogs.value = Array.isArray(value) ? value : [] }, 'user recent usage')
    } else {
      myStats.value = await getMyStats(params)
      recentUsageLogs.value = []
    }
    lastUpdatedAt.value = new Date()
  } catch (error) {
    console.warn('Failed to load user dashboard:', error)
  }
}

function applySettled(result, onValue, label) {
  if (result.status === 'fulfilled') {
    onValue(result.value)
    return
  }
  console.warn(`Failed to load ${label}:`, result.reason)
}

function normalizeAlertsStatus(value = {}) {
  return {
    alerts: value.alerts || [],
    summary: value.summary || { total: 0, error: 0, warning: 0 },
    down_channels: value.down_channels || [],
    channel_balance_alerts: value.channel_balance_alerts || [],
    low_balance_orgs: value.low_balance_orgs || [],
    low_balance_users: value.low_balance_users || [],
  }
}

function normalizeReconciliation(value = {}) {
  return {
    summary: {
      total_issues: Number(value.summary?.total_issues || 0),
      failed_task_charge_pending_refund: Number(value.summary?.failed_task_charge_pending_refund || 0),
      failed_task_cost_not_reversed: Number(value.summary?.failed_task_cost_not_reversed || 0),
      unprofitable_requests: Number(value.summary?.unprofitable_requests || 0),
    },
    failed_task_charge_pending_refund: value.failed_task_charge_pending_refund || [],
    failed_task_cost_not_reversed: value.failed_task_cost_not_reversed || [],
    unprofitable_requests: value.unprofitable_requests || [],
  }
}

function normalizeProfitAnalysis(value = {}) {
  return {
    summary: value.summary || { total_requests: 0, total_cost: 0, total_charge: 0, total_profit: 0, profit_rate: 0 },
    by_model: value.by_model || [],
    by_org: value.by_org || [],
    by_channel: value.by_channel || [],
    trend: value.trend || [],
  }
}

async function loadDashboardData(mode = dashboardMode.value) {
  if (mode === 'unknown') return
  dashboardLoading.value = true
  try {
    if (mode === 'admin') {
      await loadAdminData()
    } else {
      await loadUserData()
    }
    lastLoadedMode.value = mode
  } finally {
    dashboardLoading.value = false
  }
}

watch(dashboardMode, async mode => {
  if (mode === 'unknown' || mode === lastLoadedMode.value) return
  await loadDashboardData(mode)
})

onMounted(async () => {
  if (!userStore.user && userStore.token) {
    await userStore.fetchUser()
  }
  await loadDashboardData()
})

function money(value, digits = 2) {
  return Number(value || 0).toFixed(digits)
}

function numberText(value) {
  return Number(value || 0).toLocaleString()
}

function countText(value, zhUnit, enUnit) {
  const count = Number(value || 0)
  if (isZh.value) return `${numberText(count)} ${zhUnit}`
  return `${numberText(count)} ${count === 1 ? enUnit : `${enUnit}s`}`
}

function reminderCountText(value) {
  return countText(value, '个提醒', 'reminder')
}

function rangeTitle(zhTitle, enTitle) {
  return isZh.value
    ? `${zhTitle}（${dashboardRangeLabel.value}）`
    : `${enTitle} (${dashboardRangeLabel.value})`
}

function rangeMetricLabel(zhMetric, enMetric) {
  return isZh.value
    ? `${dashboardRangeShortLabel.value}${zhMetric}`
    : `${dashboardRangeShortLabel.value} ${enMetric}`
}

function formatNumber(value) {
  const number = Number(value || 0)
  if (number >= 1_000_000) return `${(number / 1_000_000).toFixed(1)}M`
  if (number >= 1_000) return `${(number / 1_000).toFixed(1)}K`
  return number.toLocaleString()
}

function ratioText(value) {
  return `${(Number(value || 0) * 100).toFixed(1)}%`
}

function latencyText(value) {
  const number = Number(value || 0)
  if (number >= 1000) return `${(number / 1000).toFixed(1)}s`
  return `${Math.round(number)}ms`
}

function roleLabel(role) {
  return {
    super_admin: tr('超级管理员', 'Super Admin'),
    org_admin: tr('组织管理员', 'Organization Admin'),
    user: tr('普通用户', 'User'),
  }[role] || role || '-'
}

function statusLabel(status) {
  return {
    active: tr('正常', 'Normal'),
    degraded: tr('降级', 'Degraded'),
    down: tr('离线', 'Offline'),
    disabled: tr('已下线', 'Disabled'),
  }[status] || tr('未知', 'Unknown')
}

function channelFreshnessText(value) {
  return {
    fresh: tr('新鲜', 'Fresh'),
    stale: tr('偏旧', 'Stale'),
    expired: tr('已过期', 'Expired'),
    unknown: tr('未知', 'Unknown'),
    disabled: tr('未启用', 'Disabled'),
    not_applicable: tr('不适用', 'Not applicable'),
  }[value] || (value ? dashboardFreshnessText(value) : tr('未同步', 'Unsynced'))
}

function adminChannelRow(channel) {
  const cost = channelCostMap.value.get(channel.id) || {}
  const balanceAlert = channelBalanceAlertMap.value.get(channel.id)
  const status = dashboardChannelStatus(channel, balanceAlert)
  const balance = formatDashboardBalance(channel, balanceAlert)
  return {
    id: channel.id || channel.name,
    name: channel.name || cost.channel_name || '-',
    status,
    statusText: statusLabel(status),
    models: Array.isArray(channel.models) ? channel.models.length : Number(channel.model_count || 0),
    balance: balance === '未同步' ? tr('未同步', 'Unsynced') : balance,
    freshness: channelFreshnessText(balanceAlert?.freshness || channel.balance_freshness_status),
    totalCost: Number(cost.total_cost || 0),
  }
}

function modelPercent(model) {
  const max = Math.max(...modelStats.value.map(item => Number(item.charge || 0)), 1)
  return Math.max((Number(model.charge || 0) / max) * 100, 4)
}

function profitPercent(row) {
  const max = Math.max(...adminProfitModelRows.value.map(item => Math.abs(Number(item.profit || 0))), 1)
  return Math.max((Math.abs(Number(row.profit || 0)) / max) * 100, 4)
}

function orgProfitPercent(row) {
  const max = Math.max(...adminProfitOrgRows.value.map(item => Math.abs(Number(item.profit || 0))), 1)
  return Math.max((Math.abs(Number(row.profit || 0)) / max) * 100, 4)
}

function rankColor(index) {
  return rankColors[index % rankColors.length]
}

function shortDate(value) {
  if (!value) return ''
  const parts = String(value).split('-')
  if (parts.length < 3) return value
  return `${parts[1]}/${parts[2]}`
}

function pad2(value) {
  return String(value).padStart(2, '0')
}

function formatDateValue(date) {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
}

function startOfDay(date = new Date()) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate())
}

function addDays(date, daysToAdd) {
  const next = new Date(date)
  next.setDate(next.getDate() + daysToAdd)
  return next
}

function startOfWeek(date = new Date()) {
  const start = startOfDay(date)
  const day = start.getDay()
  start.setDate(start.getDate() + (day === 0 ? -6 : 1 - day))
  return start
}

function startOfMonth(date = new Date()) {
  return new Date(date.getFullYear(), date.getMonth(), 1)
}
</script>

<style scoped>
.dashboard-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  color: var(--color-text-primary);
}

.dashboard-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 2px 0 4px;
}

.compact-head {
  align-items: center;
}

.head-copy {
  min-width: 0;
}

.role-label {
  display: inline-flex;
  margin-bottom: 6px;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 700;
}

.head-copy h1 {
  margin: 0;
  color: var(--color-text-primary);
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0;
  line-height: 1.2;
}

.head-copy p {
  margin: 6px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}

.range-switch {
  display: inline-flex;
  flex: 0 0 auto;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 7px;
  background: #fff;
}

.range-btn {
  min-width: 58px;
  height: 34px;
  padding: 0 12px;
  border: 0;
  border-right: 1px solid var(--color-border);
  background: transparent;
  color: var(--color-text-secondary);
  font-family: var(--font-sans);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.range-btn:last-child {
  border-right: 0;
}

.range-btn:hover {
  background: var(--color-bg-hover);
}

.range-btn.active {
  background: var(--color-primary);
  color: #fff;
}

.head-actions {
  display: flex;
  align-items: center;
  flex: 0 0 auto;
  gap: 14px;
}

.update-stamp {
  color: var(--color-text-muted);
  font-size: 12px;
  white-space: nowrap;
}

.admin-kpi-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}

.admin-kpi-card {
  min-height: 108px;
}

.admin-kpi-card strong.danger,
.service-health-value.danger,
.danger-text {
  color: #dc2626;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.metric-card {
  display: flex;
  min-height: 118px;
  flex-direction: column;
  justify-content: space-between;
  padding: 18px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
}

.metric-card span {
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 600;
}

.metric-card strong {
  margin-top: 10px;
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 28px;
  font-weight: 800;
  line-height: 1;
}

.metric-card small {
  margin-top: 10px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.user-balance-strip {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) auto;
  align-items: center;
  min-height: 96px;
  gap: 24px;
  padding: 20px 28px;
}

.user-balance-primary {
  min-width: 0;
}

.user-balance-primary span {
  display: block;
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 700;
}

.user-balance-primary strong {
  display: block;
  margin-top: 8px;
  color: var(--color-primary);
  font-family: var(--font-mono);
  font-size: 26px;
  font-weight: 800;
  line-height: 1;
}

.primary-link-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 88px;
  min-height: 38px;
  padding: 0 18px;
  border-radius: 7px;
  background: var(--color-primary);
  color: #fff;
  font-size: 13px;
  font-weight: 800;
  text-decoration: none;
  white-space: nowrap;
}

.primary-link-button:hover {
  background: var(--color-primary-hover, var(--color-primary));
}

.user-kpi-grid {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.metric-card strong.danger {
  color: #dc2626;
}

.user-billing-body {
  padding: 18px 24px 22px;
}

.user-billing-summary-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px;
}

.user-billing-summary-item {
  min-width: 0;
}

.user-billing-summary-item + .user-billing-summary-item {
  padding-left: 18px;
  border-left: 1px solid var(--color-border-light);
}

.user-billing-head {
  display: flex;
  align-items: center;
  gap: 9px;
  color: var(--color-text-primary);
  font-size: 13px;
}

.user-billing-head strong {
  font-weight: 800;
}

.user-billing-values {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
}

.user-billing-values strong {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 19px;
  font-weight: 800;
}

.user-billing-values span,
.user-billing-meta {
  color: var(--color-text-secondary);
  font-size: 12px;
}

.user-billing-meta {
  margin-top: 8px;
}

.user-billing-stack {
  margin-top: 18px;
}

.user-recent-table {
  min-width: 620px;
}

.org-overview-card {
  display: grid;
  grid-template-columns: minmax(220px, 1fr) minmax(150px, 0.55fr) auto;
  align-items: center;
  min-height: 86px;
  gap: 20px;
  padding: 18px 26px;
}

.org-overview-name strong {
  color: var(--color-text-primary);
  font-size: 20px;
  font-weight: 800;
}

.org-overview-stat {
  min-height: 48px;
  padding-left: 24px;
  border-left: 1px solid var(--color-border);
}

.org-overview-stat span {
  display: block;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 700;
}

.org-overview-stat strong {
  display: block;
  margin-top: 8px;
  color: #16a34a;
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 800;
}

.org-overview-stat + .org-overview-stat strong {
  color: #2563eb;
}

.org-reminder-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 30px;
  padding: 0 10px;
  border-radius: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
}

.org-reminder-pill.active {
  color: #ea580c;
}

.org-kpi-grid {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.org-main-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}

.org-ranking-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.org-reminder-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}

.org-billing-body {
  padding: 18px 24px 20px;
}

.org-billing-list {
  display: flex;
  flex-direction: column;
  margin-top: 16px;
}

.org-billing-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 110px 70px;
  align-items: center;
  min-height: 42px;
  gap: 14px;
  border-bottom: 1px solid var(--color-border-light);
}

.org-billing-row:last-child {
  border-bottom: 0;
}

.org-billing-label {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 10px;
}

.org-billing-label strong {
  color: var(--color-text-primary);
  font-size: 13px;
}

.org-top-list {
  display: flex;
  flex-direction: column;
  padding: 18px 24px 20px;
}

.org-top-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 108px 92px;
  align-items: center;
  column-gap: 18px;
}

.org-top-row {
  min-height: 42px;
}

.org-top-row + .org-top-row {
  border-top: 1px solid var(--color-border-light);
}

.org-top-name {
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.org-top-number {
  color: var(--color-text-secondary);
  text-align: right;
  white-space: nowrap;
}

.org-reminder-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 14px 18px 18px;
}

.org-reminder-row {
  display: grid;
  grid-template-columns: 30px minmax(0, 1fr) auto;
  align-items: center;
  min-height: 40px;
  gap: 10px;
  padding: 0 10px;
  border: 1px solid var(--color-border-light);
  border-radius: 7px;
}

.org-reminder-row strong {
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.org-reminder-action,
.org-reminder-row span:last-child {
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 800;
  text-decoration: none;
  white-space: nowrap;
}

.org-reminder-action:hover {
  text-decoration: underline;
}

.reminder-level {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 5px;
  font-size: 12px;
  font-weight: 800;
}

.reminder-level.high {
  background: #fef2f2;
  color: #dc2626;
}

.reminder-level.medium {
  background: #fff7ed;
  color: #ea580c;
}

.muted {
  color: var(--color-text-muted);
}

.billing-structure-panel {
  min-height: 142px;
}

.settlement-chip {
  display: inline-flex;
  align-items: center;
  min-height: 26px;
  padding: 0 10px;
  border-radius: 6px;
  background: #ecfdf5;
  color: #047857;
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
}

.billing-structure-body {
  padding: 14px 18px 16px;
}

.billing-stack {
  display: flex;
  overflow: hidden;
  height: 18px;
  border-radius: 5px;
  background: #eef2f7;
}

.billing-stack-segment {
  min-width: 0;
  height: 100%;
}

.billing-stack-segment + .billing-stack-segment {
  box-shadow: inset 1px 0 0 rgba(255, 255, 255, 0.75);
}

.billing-legend-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-top: 14px;
}

.billing-legend-item {
  min-width: 0;
}

.billing-legend-head,
.billing-legend-detail {
  display: flex;
  align-items: center;
  gap: 10px;
}

.billing-legend-head {
  justify-content: flex-start;
  flex-wrap: wrap;
}

.legend-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.billing-legend-head strong {
  color: var(--color-text-primary);
  font-size: 13px;
}

.billing-legend-share {
  display: inline-flex;
  align-items: center;
  min-height: 20px;
  padding: 0 7px;
  border-radius: 5px;
  background: #f8fafc;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 800;
}

.billing-legend-detail {
  margin-top: 8px;
  color: var(--color-text-secondary);
  font-size: 12px;
}

.billing-legend-item small {
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: 12px;
}

.billing-legend-item small {
  display: block;
  margin-top: 8px;
}

.content-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 14px;
}

.admin-top {
  grid-template-columns: minmax(0, 1.45fr) minmax(340px, 0.8fr);
}

.panel {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
}

.panel-wide {
  min-height: 300px;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px 12px;
  border-bottom: 1px solid var(--color-border-light);
}

.panel-head h2 {
  margin: 0;
  color: var(--color-text-primary);
  font-size: 15px;
  font-weight: 800;
  letter-spacing: 0;
}

.panel-head p {
  margin: 5px 0 0;
  color: var(--color-text-muted);
  font-size: 12px;
}

.panel-meta {
  display: inline-flex;
  align-items: center;
  min-height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  background: var(--sidebar-item-active-bg);
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}

.chart {
  height: 235px;
  padding: 8px 12px 12px;
}

.admin-middle-grid,
.admin-bottom-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 14px;
}

.admin-table-panel {
  min-height: 268px;
}

.admin-table-wrap {
  overflow-x: auto;
}

.admin-channel-table-wrap {
  overflow-x: hidden;
}

.admin-data-table {
  width: 100%;
  min-width: 560px;
  border-collapse: collapse;
}

.admin-channel-table {
  min-width: 0;
  table-layout: fixed;
}

.admin-data-table.admin-channel-table th,
.admin-data-table.admin-channel-table td {
  padding-right: 12px;
  padding-left: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.admin-channel-col-name {
  width: 34%;
}

.admin-channel-col-balance {
  width: 20%;
}

.admin-channel-col-freshness {
  width: 16%;
}

.admin-channel-col-status {
  width: 14%;
}

.admin-channel-col-action {
  width: 16%;
}

.admin-data-table th,
.admin-data-table td {
  height: 42px;
  padding: 0 18px;
  border-bottom: 1px solid var(--color-border-light);
  color: var(--color-text-secondary);
  font-size: 12px;
  text-align: left;
  white-space: nowrap;
}

.admin-data-table th {
  height: 34px;
  color: var(--color-text-muted);
  font-weight: 600;
}

.admin-data-table tbody tr:last-child td {
  border-bottom: 0;
}

.admin-data-table .right {
  text-align: right;
}

.cell-name {
  display: inline-block;
  max-width: 210px;
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 700;
  text-overflow: ellipsis;
  vertical-align: middle;
}

.admin-channel-table .cell-name {
  display: block;
  max-width: min(170px, 100%);
}

.admin-channel-table .status-pill {
  display: inline-flex;
  box-sizing: border-box;
  max-width: 100%;
  padding-right: 7px;
  padding-left: 7px;
  white-space: nowrap;
}

.admin-channel-table .table-action {
  box-sizing: border-box;
  max-width: 100%;
  padding-right: 6px;
  padding-left: 6px;
  white-space: nowrap;
}

.cell-mono {
  font-family: var(--font-mono);
}

.issue-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.issue-cell strong {
  display: block;
  max-width: 250px;
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 800;
  text-overflow: ellipsis;
}

.issue-cell small {
  display: block;
  margin-top: 3px;
  color: var(--color-text-muted);
}

.issue-mark {
  flex: 0 0 auto;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #f59e0b;
}

.issue-mark.down {
  background: #ef4444;
}

.issue-mark.degraded {
  background: #f59e0b;
}

.table-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 26px;
  padding: 0 9px;
  border: 1px solid #ddd6fe;
  border-radius: 6px;
  background: #fff;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 800;
  text-decoration: none;
}

.table-action:hover {
  background: var(--sidebar-item-active-bg);
}

.service-health-list {
  display: flex;
  flex-direction: column;
  padding: 6px 18px 12px;
}

.service-health-row {
  display: grid;
  grid-template-columns: minmax(110px, 1fr) 92px 96px;
  align-items: center;
  min-height: 48px;
  gap: 14px;
  border-bottom: 1px solid var(--color-border-light);
}

.service-health-row:last-child {
  border-bottom: 0;
}

.service-health-label strong {
  display: block;
  color: var(--color-text-primary);
  font-size: 13px;
}

.service-health-label small {
  display: block;
  margin-top: 3px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.service-health-value {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 800;
  text-align: right;
}

.sparkline {
  width: 96px;
  height: 28px;
}

.sparkline polyline {
  fill: none;
  stroke: var(--color-primary);
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 2;
}

.billing-list,
.rank-list,
.table-list,
.info-list {
  display: flex;
  flex-direction: column;
  padding: 14px 18px 18px;
}

.billing-list {
  gap: 16px;
}

.billing-row {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.billing-row-head,
.billing-row-meta,
.rank-line,
.info-row,
.table-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.billing-row-head span {
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 700;
}

.billing-row-head strong,
.rank-line span {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 800;
}

.billing-row-meta,
.billing-row-extra {
  color: var(--color-text-muted);
  font-size: 12px;
}

.bar-track {
  height: 7px;
  overflow: hidden;
  border-radius: 999px;
  background: #eef2f7;
}

.bar-track.thin {
  height: 5px;
}

.bar-fill {
  height: 100%;
  border-radius: inherit;
  transition: width 0.25s ease;
}

.table-list {
  gap: 8px;
}

.table-row {
  min-height: 56px;
  padding: 10px 12px;
  border-radius: 7px;
  background: var(--color-bg-page);
}

.main-cell {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 10px;
}

.main-cell strong,
.rank-line strong {
  display: block;
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.main-cell small,
.rank-main small {
  display: block;
  margin-top: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.status-dot {
  flex: 0 0 auto;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #94a3b8;
}

.status-dot.active {
  background: #14b8a6;
}

.status-dot.degraded {
  background: #f59e0b;
}

.status-dot.down,
.status-dot.disabled {
  background: #ef4444;
}

.status-pill {
  flex: 0 0 auto;
  padding: 4px 9px;
  border-radius: 999px;
  background: #eef2f7;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 700;
}

.status-pill.active {
  background: #ecfdf5;
  color: #047857;
}

.status-pill.degraded {
  background: #fffbeb;
  color: #b45309;
}

.status-pill.down,
.status-pill.disabled {
  background: #fef2f2;
  color: #dc2626;
}

.context-link {
  flex: 0 0 auto;
  padding: 5px 9px;
  border-radius: 6px;
  background: #eef2ff;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 800;
  text-decoration: none;
}

.context-link:hover {
  background: var(--sidebar-item-active-bg);
}

.rank-list {
  gap: 12px;
}

.rank-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.rank-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
  border-radius: 6px;
  background: var(--color-bg-page);
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 800;
}

.rank-main {
  min-width: 0;
  flex: 1;
}

.rank-line {
  margin-bottom: 6px;
}

.balance-alert {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 14px;
  border: 1px solid #fde68a;
  border-radius: 8px;
  background: #fffbeb;
}

.balance-alert div {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.balance-alert strong {
  color: #92400e;
  font-size: 13px;
}

.balance-alert span {
  color: #a16207;
  font-size: 12px;
}

.balance-alert a {
  flex: 0 0 auto;
  color: #7c2d12;
  font-size: 13px;
  font-weight: 800;
  text-decoration: none;
}

.info-list {
  gap: 2px;
}

.info-row {
  min-height: 38px;
  border-bottom: 1px solid var(--color-border-light);
}

.info-row:last-child {
  border-bottom: 0;
}

.info-row span {
  color: var(--color-text-muted);
  font-size: 13px;
}

.info-row strong {
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 700;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-state {
  padding: 34px 16px;
  color: var(--color-text-muted);
  font-size: 13px;
  text-align: center;
}

@media (max-width: 1200px) {
  .metric-grid,
  .admin-kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .admin-top,
  .content-grid,
  .admin-middle-grid,
  .admin-bottom-grid,
  .org-main-grid,
  .org-ranking-grid,
  .org-reminder-grid,
  .org-overview-card {
    grid-template-columns: 1fr;
  }

  .org-kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .billing-legend-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .dashboard-head,
  .compact-head,
  .balance-alert {
    align-items: flex-start;
    flex-direction: column;
  }

  .head-actions,
  .range-switch {
    width: 100%;
  }

  .range-btn {
    flex: 1;
    min-width: 0;
  }

  .metric-grid,
  .admin-kpi-grid,
  .org-kpi-grid,
  .billing-legend-grid {
    grid-template-columns: 1fr;
  }

  .org-overview-card {
    gap: 12px;
    padding: 18px;
  }

  .user-balance-strip,
  .user-billing-summary-row {
    grid-template-columns: 1fr;
  }

  .user-balance-strip {
    align-items: stretch;
    gap: 16px;
    padding: 18px;
  }

  .user-billing-summary-item + .user-billing-summary-item {
    padding-left: 0;
    padding-top: 14px;
    border-left: 0;
    border-top: 1px solid var(--color-border-light);
  }

  .org-overview-stat {
    padding-left: 0;
    border-left: 0;
  }

  .org-billing-row,
  .org-top-row,
  .org-reminder-row {
    grid-template-columns: 1fr;
    gap: 7px;
    padding: 10px 0;
  }

  .metric-card {
    min-height: 104px;
  }

  .metric-card strong {
    font-size: 24px;
  }

  .service-health-row {
    grid-template-columns: 1fr;
    gap: 8px;
    padding: 12px 0;
  }

  .service-health-value {
    text-align: left;
  }
}
</style>
