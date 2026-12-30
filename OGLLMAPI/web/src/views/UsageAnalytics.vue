<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">{{ tr('使用分析') }}</h2>
        <p class="page-desc">{{ pageDesc }}</p>
      </div>
      <div class="header-switches">
        <div class="switch-group" :aria-label="tr('统计范围')">
          <button v-for="opt in periodOptions" :key="opt.value"
            :class="['switch-btn', { active: range === opt.value }]" type="button"
            @click="setRange(opt.value)">{{ opt.label }}</button>
        </div>
        <div class="switch-group" :aria-label="tr('时间粒度')">
          <button v-for="opt in granularityOptions" :key="opt.value"
            :class="['switch-btn', { active: granularity === opt.value }]" type="button"
            @click="setGranularity(opt.value)">{{ opt.label }}</button>
        </div>
        <div class="switch-group" :aria-label="tr('指标')">
          <button v-for="opt in metricOptions" :key="opt.value"
            :class="['switch-btn', { active: metric === opt.value }]" type="button"
            @click="setMetric(opt.value)">{{ opt.label }}</button>
        </div>
      </div>
    </div>

    <div v-if="loading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载使用分析">
      <MetricCardsSkeleton :count="4" />
      <el-skeleton :rows="6" animated />
      <el-skeleton :rows="8" animated />
    </div>
    <div v-else>
      <!-- KPI Cards -->
      <div class="grid-4" style="margin-bottom:20px">
        <div class="metric-card">
          <div class="metric-label">{{ tr('总 Token') }}</div>
          <div class="metric-value">{{ compactNumber(summary.total_tokens) }}</div>
          <div class="metric-sub">{{ tr('不含按次/按秒计费调用') }}</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">{{ tr('请求数') }}</div>
          <div class="metric-value">{{ completedCount.toLocaleString() }}</div>
          <div class="metric-sub">{{ tr('进行中') }} {{ summary.running_count || 0 }} {{ tr('条') }}</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">{{ tr('消费金额') }}</div>
          <div class="metric-value">¥{{ money(summary.total_charge) }}</div>
          <div class="metric-sub" v-if="isSuperAdmin">{{ tr('成本') }} ¥{{ money(summary.total_cost) }} · {{ tr('毛利') }} ¥{{ money(summary.total_charge - summary.total_cost) }}</div>
          <div class="metric-sub" v-else>{{ periodText }}</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">{{ tr('成功率') }}</div>
          <div class="metric-value">{{ percent(summary.success_rate) }}</div>
          <div class="metric-sub">{{ tr('失败') }} {{ summary.failed_count.toLocaleString() }} {{ tr('条') }}</div>
        </div>
      </div>

      <!-- Trend -->
      <div class="content-card" style="margin-bottom:20px">
        <div class="card-header">
          <h3>{{ tr('消耗趋势') }}</h3>
          <button class="export-btn" type="button" @click="exportTrendCsv">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            {{ tr('导出') }}
          </button>
        </div>
        <div class="card-body-pad">
          <v-chart v-if="trend.length" :option="trendOpt" autoresize style="height:280px" @click="onTrendClick" />
          <div v-else class="empty-state"><div class="empty-text">{{ tr('当前范围暂无数据') }}</div></div>
        </div>
      </div>

      <!-- Distribution: ranking + pie -->
      <div v-if="showRanking" class="grid-2">
        <div class="content-card">
          <div class="card-header"><h3>{{ rankingTitle }}</h3></div>
          <div class="card-body-pad">
            <v-chart v-if="rankingRows.length" :option="rankOpt" autoresize style="height:320px" @click="onRankClick" />
            <div v-else class="empty-state"><div class="empty-text">{{ tr('当前范围暂无数据') }}</div></div>
          </div>
        </div>
        <div class="content-card">
          <div class="card-header"><h3>{{ tr('模型占比') }}</h3></div>
          <div class="card-body-pad">
            <v-chart v-if="modelRows.length" :option="pieOpt" autoresize style="height:320px" @click="onPieClick" />
            <div v-else class="empty-state"><div class="empty-text">{{ tr('当前范围暂无数据') }}</div></div>
          </div>
        </div>
      </div>
      <div v-else class="content-card">
        <div class="card-header"><h3>{{ tr('模型占比') }}</h3></div>
        <div class="card-body-pad">
          <v-chart v-if="modelRows.length" :option="widePieOpt" autoresize style="height:320px" @click="onPieClick" />
          <div v-else class="empty-state"><div class="empty-text">{{ tr('当前范围暂无数据') }}</div></div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  getUsageSummary,
  getUsageByModel,
  getUsageByOrg,
  getUsageByUser,
  getUsageTrend,
} from '../api'
import { useUserStore } from '../stores/user'
import MetricCardsSkeleton from '../components/MetricCardsSkeleton.vue'
import { tt } from '../i18n/runtime'
import { USAGE_PERIOD_OPTIONS, buildUsageSummaryParams, parseUsageDaysParam, usagePeriodText } from '../utils/usage-filters'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { BarChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

use([BarChart, PieChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer])

const { locale } = useI18n()
const tr = text => tt(text, undefined, locale.value)
const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const isSuperAdmin = computed(() => userStore.isSuperAdmin)
const isOrgAdmin = computed(() => userStore.isOrgAdmin)
const showRanking = computed(() => isSuperAdmin.value || isOrgAdmin.value)

const periodOptions = USAGE_PERIOD_OPTIONS
const granularityOptions = [
  { value: 'day', label: '按日' },
  { value: 'week', label: '按周' },
  { value: 'month', label: '按月' },
]
const metricOptions = computed(() => {
  const base = [
    { value: 'tokens', label: 'Token' },
    { value: 'requests', label: '次数' },
    { value: 'charge', label: '消费金额' },
  ]
  if (isSuperAdmin.value) base.push({ value: 'cost', label: '成本' })
  return base
})

const range = ref(parseUsageDaysParam(route.query.period) || 'all')
const granularity = ref('day')
const metric = ref('tokens')
const loading = ref(false)

const summary = ref({
  total_requests: 0, total_tokens: 0, success_count: 0, failed_count: 0,
  running_count: 0, success_rate: 0, total_charge: 0, total_cost: 0,
})
const trend = ref([])
const orgRows = ref([])
const userRows = ref([])
const modelRows = ref([])

const completedCount = computed(() => Number(summary.value.success_count || 0) + Number(summary.value.failed_count || 0))
const periodText = computed(() => usagePeriodText(range.value))
const pageDesc = computed(() => {
  if (isSuperAdmin.value) return tr('组织消耗对比与模型占比，点击图表可下钻到明细')
  if (isOrgAdmin.value) return tr('组织成员消耗对比与模型占比，点击图表可下钻到明细')
  return tr('个人 Token 消耗趋势与模型占比，点击图表可下钻到明细')
})
const rankingTitle = computed(() =>
  isSuperAdmin.value
    ? tr('组织消耗排行')
    : tr('成员消耗排行'),
)

const rankingRows = computed(() => (isSuperAdmin.value ? orgRows.value : userRows.value))

// ── 格式化 ──
function compactNumber(n) {
  const v = Number(n || 0)
  if (v >= 1_000_000_000) return (v / 1_000_000_000).toFixed(1) + 'B'
  if (v >= 1_000_000) return (v / 1_000_000).toFixed(1) + 'M'
  if (v >= 1_000) return (v / 1_000).toFixed(1) + 'K'
  return v.toLocaleString()
}
function money(n) { return Number(n || 0).toFixed(2) }
function percent(v) { return `${(Number(v || 0) * 100).toFixed(1)}%` }
function metricValue(row) { return Number(row[metric.value] || 0) }
function metricLabel() { return metricOptions.value.find(o => o.value === metric.value)?.label || metric.value }
function metricText(row) {
  const v = metricValue(row)
  return metric.value === 'charge' || metric.value === 'cost' ? `¥${Number(v).toFixed(4)}` : compactNumber(v)
}
function bucketLabel(dateStr) {
  const [y, m, d] = dateStr.split('-').map(Number)
  if (granularity.value === 'month') return `${y}-${String(m).padStart(2, '0')}`
  return `${m}/${String(d).padStart(2, '0')}`
}
function bucketRangeText(dateStr) {
  const [y, m, d] = dateStr.split('-').map(Number)
  const start = new Date(y, m - 1, d)
  const fmt = dt => `${dt.getMonth() + 1}/${dt.getDate()}`
  if (granularity.value === 'month') {
    const end = m === 12 ? new Date(y + 1, 0, 0) : new Date(y, m, 0)
    return `${y}-${String(m).padStart(2, '0')}（${fmt(start)} ~ ${fmt(end)}）`
  }
  if (granularity.value === 'week') {
    const end = new Date(start.getTime() + 6 * 86400000)
    return `${fmt(start)} ~ ${fmt(end)}`
  }
  return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`
}

const tooltipStyle = {
  backgroundColor: '#fff',
  borderColor: '#ebebeb',
  borderWidth: 1,
  textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif' },
}

// ── 趋势图（柱状） ──
const trendOpt = computed(() => ({
  grid: { left: 12, right: 16, top: 24, bottom: 28, containLabel: true },
  tooltip: {
    ...tooltipStyle,
    trigger: 'axis',
    formatter: params => {
      const p = params[0]
      const row = trend.value[p.dataIndex] || {}
      const head = `<div style="font-weight:600;margin-bottom:2px">${bucketRangeText(row.date || '')}</div>`
      return `${head}${tr('Token')}: ${compactNumber(row.tokens)}<br>${tr('请求数')}: ${Number(row.requests || 0).toLocaleString()}<br>${tr('消费金额')}: ¥${Number(row.charge || 0).toFixed(4)}`
    },
  },
  xAxis: {
    type: 'category', data: trend.value.map(d => bucketLabel(d.date)),
    axisLine: { show: false }, axisTick: { show: false },
    axisLabel: { fontSize: 10, color: '#999', margin: 8 },
  },
  yAxis: {
    type: 'value',
    axisLine: { show: false }, axisTick: { show: false },
    splitLine: { lineStyle: { color: '#f0f0f2', type: 'dashed' } },
    axisLabel: {
      fontSize: 10, color: '#999',
      formatter: v => (metric.value === 'charge' || metric.value === 'cost') ? `¥${compactNumber(v)}` : compactNumber(v),
    },
  },
  series: [{
    type: 'bar', data: trend.value.map(d => metricValue(d)), barMaxWidth: 28,
    itemStyle: { color: '#7c3aed', borderRadius: [3, 3, 0, 0] },
  }],
}))

// ── 排行图（横向条形，Top10 + 其他） ──
const rankBars = computed(() => {
  const rows = [...rankingRows.value].sort((a, b) => metricValue(b) - metricValue(a))
  const top = rows.slice(0, 10)
  const rest = rows.slice(10)
  const bars = top.map(r => ({
    name: isSuperAdmin.value ? r.org_name : (r.username || '-'),
    value: metricValue(r), row: r,
  }))
  if (rest.length) {
    const other = { requests: 0, tokens: 0, charge: 0, cost: 0 }
    rest.forEach(r => {
      other.requests += Number(r.requests || 0)
      other.tokens += Number(r.tokens || 0)
      other.charge += Number(r.charge || 0)
      other.cost += Number(r.cost || 0)
    })
    bars.push({ name: tr('其他'), value: metricValue(other), row: null })
  }
  return bars.reverse() // 横向条形从下到上升序绘制，最大值在顶部
})

const rankOpt = computed(() => ({
  grid: { left: 12, right: 24, top: 12, bottom: 10, containLabel: true },
  tooltip: {
    ...tooltipStyle,
    trigger: 'item',
    formatter: params => {
      const bar = rankBars.value[params.dataIndex]
      if (!bar) return ''
      const head = `<div style="font-weight:600;margin-bottom:2px">${bar.name}</div>`
      return `${head}${tr('请求数')}: ${Number(bar.row?.requests || 0).toLocaleString()}<br>${tr('Token')}: ${compactNumber(bar.row?.tokens)}<br>${tr('消费金额')}: ¥${Number(bar.row?.charge || 0).toFixed(4)}`
    },
  },
  xAxis: {
    type: 'value',
    axisLine: { show: false }, axisTick: { show: false },
    splitLine: { lineStyle: { color: '#f0f0f2', type: 'dashed' } },
    axisLabel: {
      fontSize: 10, color: '#999',
      formatter: v => (metric.value === 'charge' || metric.value === 'cost') ? `¥${compactNumber(v)}` : compactNumber(v),
    },
  },
  yAxis: {
    type: 'category', data: rankBars.value.map(b => b.name),
    axisLine: { show: false }, axisTick: { show: false },
    axisLabel: { fontSize: 11, color: '#555', width: 96, overflow: 'truncate' },
  },
  series: [{
    type: 'bar', data: rankBars.value.map(b => b.value), barMaxWidth: 16,
    itemStyle: { color: '#7c3aed', borderRadius: [0, 3, 3, 0] },
    label: {
      show: true, position: 'right', fontSize: 10, color: '#999',
      formatter: p => {
        const v = p.value
        return (metric.value === 'charge' || metric.value === 'cost') ? `¥${compactNumber(v)}` : compactNumber(v)
      },
    },
  }],
}))

// ── 饼图（Top5 + 其他，紫色系单色阶） ──
const PIE_COLORS = ['#7c3aed', '#9d6fe8', '#bd93f2', '#d9bdf7', '#eed9fb', '#94a3b8']

const pieData = computed(() => {
  const rows = [...modelRows.value].sort((a, b) => metricValue(b) - metricValue(a))
  const top = rows.slice(0, 5)
  const rest = rows.slice(5)
  const data = top.map(r => ({ name: r.model, value: metricValue(r), row: r }))
  if (rest.length) {
    const other = { requests: 0, tokens: 0, charge: 0 }
    rest.forEach(r => {
      other.requests += Number(r.requests || 0)
      other.tokens += Number(r.tokens || 0)
      other.charge += Number(r.charge || 0)
    })
    data.push({ name: tr('其他'), value: metricValue(other), row: null })
  }
  return data
})

function buildPieOpt(withLegend) {
  return {
    tooltip: {
      ...tooltipStyle,
      trigger: 'item',
      formatter: params => {
        const item = pieData.value[params.dataIndex]
        if (!item) return ''
        const head = `<div style="font-weight:600;margin-bottom:2px">${params.name}</div>`
        return `${head}${metricLabel()}: ${metricText(item)}（${params.percent}%）`
      },
    },
    legend: withLegend
      ? { orient: 'vertical', right: 0, top: 'center', itemWidth: 10, itemHeight: 10, textStyle: { fontSize: 11, color: '#555' }, formatter: name => {
          const item = pieData.value.find(d => d.name === name)
          if (!item) return name
          const total = pieData.value.reduce((s, d) => s + d.value, 0)
          const share = total > 0 ? ` ${((item.value / total) * 100).toFixed(1)}%` : ''
          return `${name.length > 18 ? name.slice(0, 18) + '…' : name}${share}`
        } }
      : { bottom: 0, left: 'center', itemWidth: 10, itemHeight: 10, textStyle: { fontSize: 11, color: '#555' } },
    series: [{
      type: 'pie', radius: ['42%', '68%'], center: withLegend ? ['34%', '50%'] : ['50%', '42%'],
      avoidLabelOverlap: true,
      itemStyle: { borderColor: '#fff', borderWidth: 2, borderRadius: 3 },
      label: { show: false },
      emphasis: { label: { show: false } },
      data: pieData.value.map((d, i) => ({ ...d, itemStyle: { color: PIE_COLORS[i % PIE_COLORS.length] } })),
    }],
  }
}
const pieOpt = computed(() => buildPieOpt(true))
const widePieOpt = computed(() => buildPieOpt(false))

// ── 下钻 ──
function drillToUsage(extra) {
  router.push({ path: '/usage', query: { period: range.value, ...extra } })
}
function onTrendClick(params) {
  const row = trend.value[params.dataIndex]
  if (!row) return
  const [y, m, d] = row.date.split('-').map(Number)
  const start = new Date(y, m - 1, d)
  const end = granularity.value === 'month'
    ? new Date(y, m, 1)
    : granularity.value === 'week'
      ? new Date(start.getTime() + 7 * 86400000)
      : new Date(start.getTime() + 86400000)
  drillToUsage({ start_date: start.toISOString(), end_date: end.toISOString() })
}
function onRankClick(params) {
  const bar = rankBars.value[params.dataIndex]
  if (!bar?.row) return // 「其他」聚合项不下钻
  if (isSuperAdmin.value) {
    drillToUsage({ org_id: bar.row.org_id || 'personal', org_name: bar.row.org_name || '' })
  } else {
    drillToUsage({ user_id: bar.row.user_id, username: bar.row.username || '' })
  }
}
function onPieClick(params) {
  const item = pieData.value[params.dataIndex]
  if (!item?.row) return
  drillToUsage({ model: item.row.model })
}

// ── 导出 ──
function downloadCsv(filename, rows) {
  const bom = '\ufeff'
  const csv = rows.map(r => r.map(cell => {
    const text = String(cell ?? '')
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
  }).join(',')).join('\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([bom + csv], { type: 'text/csv;charset=utf-8' }))
  link.download = filename
  link.click()
  URL.revokeObjectURL(link.href)
}
function exportTrendCsv() {
  const header = [tr('时间段'), tr('Token'), tr('请求数'), tr('消费金额')]
  const rows = trend.value.map(d => [bucketRangeText(d.date), d.tokens || 0, d.requests || 0, Number(d.charge || 0).toFixed(4)])
  downloadCsv(`usage_trend_${new Date().toISOString().slice(0, 10)}.csv`, [header, ...rows])
}

// ── 加载 ──
function setRange(value) { range.value = value; load() }
function setGranularity(value) { granularity.value = value; loadTrend() }
function setMetric(value) { metric.value = value }

async function loadTrend() {
  try {
    const data = await getUsageTrend({ ...buildUsageSummaryParams(range.value), granularity: granularity.value })
    trend.value = Array.isArray(data) ? data : []
  } catch (e) { console.warn('trend failed:', e); trend.value = [] }
}

async function load() {
  loading.value = true
  try {
    const params = buildUsageSummaryParams(range.value)
    const requests = [
      getUsageSummary(params).then(v => { summary.value = { ...summary.value, ...v } }).catch(e => console.warn('summary failed:', e)),
      getUsageByModel(params).then(v => { modelRows.value = Array.isArray(v) ? v : [] }).catch(e => console.warn('by-model failed:', e)),
      loadTrend(),
    ]
    if (isSuperAdmin.value) {
      requests.push(getUsageByOrg({ ...params, limit: 100 }).then(v => { orgRows.value = Array.isArray(v) ? v : [] }).catch(e => console.warn('by-org failed:', e)))
    } else if (isOrgAdmin.value) {
      requests.push(getUsageByUser({ ...params, limit: 100 }).then(v => { userRows.value = Array.isArray(v) ? v : [] }).catch(e => console.warn('by-user failed:', e)))
    }
    await Promise.all(requests)
  } finally { loading.value = false }
}

onMounted(async () => {
  if (!userStore.user) {
    try { await userStore.fetchUser() } catch (e) { console.warn('fetchUser failed:', e) }
  }
  load()
})
</script>

<style scoped>
.dark-page { min-height: 100%; }
.header-switches { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.switch-group {
  display: inline-flex; padding: 3px; gap: 2px;
  background: #f2f3f5; border-radius: 8px;
}
.switch-btn {
  border: none; background: transparent; cursor: pointer;
  padding: 5px 12px; border-radius: 6px;
  font-size: 12px; color: #666; transition: all 0.15s ease;
}
.switch-btn:hover { color: #1a1a1a; }
.switch-btn.active {
  background: #fff; color: #7c3aed; font-weight: 600;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}
.export-btn {
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--color-border-light, #e5e7eb); background: #fff;
  color: #666; font-size: 12px; padding: 4px 10px; border-radius: 6px; cursor: pointer;
}
.export-btn:hover { color: #7c3aed; border-color: #7c3aed; }
</style>
