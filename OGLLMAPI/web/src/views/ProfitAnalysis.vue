<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">利润分析</h2>
        <p class="page-desc">上游成本与收入对比，毛利分布与趋势</p>
      </div>
      <DarkSelect v-model="days" :options="daysOptions" style="width:120px" :filterable="false" @change="load" />
    </div>

    <div v-if="loading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载利润分析">
      <MetricCardsSkeleton :count="4" />
      <el-skeleton :rows="6" animated />
      <el-skeleton :rows="8" animated />
    </div>
    <div v-else>
      <!-- Summary Cards -->
      <div class="grid-4" style="margin-bottom:20px">
        <div class="metric-card">
          <div class="metric-label">总收入</div>
          <div class="metric-value">¥{{ data.summary.total_charge.toFixed(2) }}</div>
          <div class="metric-sub">CNY</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">上游成本</div>
          <div class="metric-value">¥{{ data.summary.total_cost.toFixed(2) }}</div>
          <div class="metric-sub">CNY</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">毛利润</div>
          <div class="metric-value" :class="{ 'text-danger': data.summary.total_profit < 0 }">
            ¥{{ data.summary.total_profit.toFixed(2) }}
          </div>
          <div class="metric-sub">收入 - 成本</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">毛利率</div>
          <div class="metric-value" :class="{ 'text-danger': data.summary.profit_rate < 0 }">
            {{ data.summary.profit_rate }}%
          </div>
          <div class="metric-sub">{{ data.summary.total_requests.toLocaleString() }} 次请求</div>
        </div>
      </div>

      <!-- ECharts: Profit Trend + Revenue vs Cost -->
      <div class="grid-2" style="margin-bottom:20px">
        <div class="content-card">
          <div class="card-header"><h3>毛利趋势</h3></div>
          <div class="card-body-pad">
            <v-chart v-if="data.trend.length" :option="profitTrendOpt" autoresize style="height:220px" />
            <div v-else class="empty-state"><div class="empty-text">暂无数据</div></div>
          </div>
        </div>
        <div class="content-card">
          <div class="card-header"><h3>收入 vs 成本</h3></div>
          <div class="card-body-pad">
            <v-chart v-if="data.trend.length" :option="revenueVsCostOpt" autoresize style="height:220px" />
            <div v-else class="empty-state"><div class="empty-text">暂无数据</div></div>
          </div>
        </div>
      </div>

      <!-- Tables -->
      <div class="grid-2">
        <div class="content-card">
          <div class="card-header"><h3>模型利润排行</h3></div>
          <div class="card-body">
            <table class="data-table">
              <thead>
                <tr>
                  <th>模型</th>
                  <th class="right">请求数</th>
                  <th class="right">收入</th>
                  <th class="right">成本</th>
                  <th class="right">毛利润</th>
                  <th class="right">毛利率</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in pagedModels" :key="row.model" class="data-row">
                  <td><span class="cell-name">{{ row.model }}</span></td>
                  <td class="right cell-mono">{{ row.requests.toLocaleString() }}</td>
                  <td class="right cell-mono">¥{{ row.charge.toFixed(4) }}</td>
                  <td class="right cell-mono">¥{{ row.cost.toFixed(4) }}</td>
                  <td class="right">
                    <span class="cell-mono" :class="{ 'text-danger': row.profit < 0 }">¥{{ row.profit.toFixed(4) }}</span>
                  </td>
                  <td class="right">
                    <span class="cell-mono" :class="{ 'text-danger': row.profit_rate < 0 }">{{ row.profit_rate }}%</span>
                  </td>
                </tr>
                <tr v-if="!data.by_model.length">
                  <td colspan="6" class="table-empty">暂无数据</td>
                </tr>
              </tbody>
            </table>
            <div v-if="modelTotalPages > 1" class="page-nav">
              <button class="page-btn" :disabled="modelPage <= 1" @click="modelPage--">&lt;</button>
              <span class="page-info">{{ modelPage }} / {{ modelTotalPages }}</span>
              <button class="page-btn" :disabled="modelPage >= modelTotalPages" @click="modelPage++">&gt;</button>
            </div>
          </div>
        </div>

        <div class="content-card">
          <div class="card-header"><h3>组织收入排行</h3></div>
          <div class="card-body">
            <table class="data-table">
              <thead>
                <tr>
                  <th>组织</th>
                  <th class="right">请求数</th>
                  <th class="right">收入</th>
                  <th class="right">成本</th>
                  <th class="right">毛利润</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in pagedOrgs" :key="row.org" class="data-row">
                  <td><span class="cell-name">{{ row.org }}</span></td>
                  <td class="right cell-mono">{{ row.requests.toLocaleString() }}</td>
                  <td class="right cell-mono">¥{{ row.charge.toFixed(4) }}</td>
                  <td class="right cell-mono">¥{{ row.cost.toFixed(4) }}</td>
                  <td class="right">
                    <span class="cell-mono" :class="{ 'text-danger': row.profit < 0 }">¥{{ row.profit.toFixed(4) }}</span>
                  </td>
                </tr>
                <tr v-if="!data.by_org.length">
                  <td colspan="5" class="table-empty">暂无组织数据</td>
                </tr>
              </tbody>
            </table>
            <div v-if="orgTotalPages > 1" class="page-nav">
              <button class="page-btn" :disabled="orgPage <= 1" @click="orgPage--">&lt;</button>
              <span class="page-info">{{ orgPage }} / {{ orgTotalPages }}</span>
              <button class="page-btn" :disabled="orgPage >= orgTotalPages" @click="orgPage++">&gt;</button>
            </div>
          </div>
        </div>
      </div>

      <div class="content-card" style="margin-top:20px">
        <div class="card-header">
          <div>
            <h3>供应商成本与利润</h3>
            <div class="card-sub">优先使用已确认供应商成本，缺失时回退旧成本字段</div>
          </div>
        </div>
        <div class="card-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>供应商</th>
                <th class="right">请求数</th>
                <th class="right">分摊收入</th>
                <th class="right">供应商成本</th>
                <th class="right">毛利润</th>
                <th class="right">毛利率</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in pagedChannels" :key="row.channel" class="data-row">
                <td><span class="cell-name">{{ row.channel }}</span></td>
                <td class="right cell-mono">{{ row.requests.toLocaleString() }}</td>
                <td class="right cell-mono">¥{{ row.charge.toFixed(4) }}</td>
                <td class="right cell-mono">¥{{ row.cost.toFixed(4) }}</td>
                <td class="right">
                  <span class="cell-mono" :class="{ 'text-danger': row.profit < 0 }">¥{{ row.profit.toFixed(4) }}</span>
                </td>
                <td class="right">
                  <span class="cell-mono" :class="{ 'text-danger': row.profit_rate < 0 }">{{ row.profit_rate }}%</span>
                </td>
              </tr>
              <tr v-if="!data.by_channel.length">
                <td colspan="6" class="table-empty">暂无供应商成本数据</td>
              </tr>
            </tbody>
          </table>
          <div v-if="channelTotalPages > 1" class="page-nav">
            <button class="page-btn" :disabled="channelPage <= 1" @click="channelPage--">&lt;</button>
            <span class="page-info">{{ channelPage }} / {{ channelTotalPages }}</span>
            <button class="page-btn" :disabled="channelPage >= channelTotalPages" @click="channelPage++">&gt;</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { getProfitAnalysis } from '../api'
import DarkSelect from '../components/DarkSelect.vue'
import MetricCardsSkeleton from '../components/MetricCardsSkeleton.vue'
import { tt } from '../i18n/runtime'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

use([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer])

const { locale } = useI18n()
const tr = text => tt(text, undefined, locale.value)

const daysOptions = [
  { value: 7, label: '近 7 天' },
  { value: 30, label: '近 30 天' },
  { value: 90, label: '近 90 天' },
]

const days = ref(30)
const loading = ref(false)

const data = reactive({
  summary: { total_requests: 0, total_cost: 0, total_charge: 0, total_profit: 0, profit_rate: 0, total_tokens: 0 },
  by_model: [],
  by_org: [],
  by_channel: [],
  trend: [],
})

const PAGE_SIZE = 10
const modelPage = ref(1)
const orgPage = ref(1)
const channelPage = ref(1)
const modelTotalPages = computed(() => Math.ceil(data.by_model.length / PAGE_SIZE) || 1)
const orgTotalPages = computed(() => Math.ceil(data.by_org.length / PAGE_SIZE) || 1)
const channelTotalPages = computed(() => Math.ceil(data.by_channel.length / PAGE_SIZE) || 1)
const pagedModels = computed(() => data.by_model.slice((modelPage.value - 1) * PAGE_SIZE, modelPage.value * PAGE_SIZE))
const pagedOrgs = computed(() => data.by_org.slice((orgPage.value - 1) * PAGE_SIZE, orgPage.value * PAGE_SIZE))
const pagedChannels = computed(() => data.by_channel.slice((channelPage.value - 1) * PAGE_SIZE, channelPage.value * PAGE_SIZE))

function shortDate(d) {
  const parts = d.split('-')
  return `${parts[1]}/${parts[2]}`
}

const tooltipStyle = {
  backgroundColor: '#fff',
  borderColor: '#ebebeb',
  borderWidth: 1,
  textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif' },
}

// Profit Trend — area chart showing daily profit
const profitTrendOpt = computed(() => {
  const dates = data.trend.map(d => shortDate(d.date))
  const profits = data.trend.map(d => d.profit || 0)
  return {
    grid: { left: 46, right: 16, top: 12, bottom: 28, containLabel: false },
    tooltip: {
      ...tooltipStyle,
      trigger: 'axis',
      formatter: params => {
        const p = params[0]
        return `<div style="font-weight:600;margin-bottom:2px">${p.name}</div>${tr('毛利')}: ¥${p.value.toFixed(4)}`
      },
    },
    xAxis: {
      type: 'category', data: dates, boundaryGap: false,
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { fontSize: 10, color: '#999', margin: 8 },
    },
    yAxis: {
      type: 'value',
      axisLine: { show: false }, axisTick: { show: false },
      splitLine: { lineStyle: { color: '#f0f0f2', type: 'dashed' } },
      axisLabel: { fontSize: 10, color: '#999', formatter: v => `¥${v}` },
    },
    series: [{
      type: 'line', data: profits,
      smooth: true, symbol: 'circle', symbolSize: 5, showSymbol: false,
      lineStyle: { width: 2, color: '#7c3aed' },
      itemStyle: { color: '#7c3aed' },
      areaStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(124,58,237,0.18)' },
            { offset: 1, color: 'rgba(124,58,237,0.02)' },
          ],
        },
      },
    }],
  }
})

// Revenue vs Cost — grouped bar chart
const revenueVsCostOpt = computed(() => {
  const dates = data.trend.map(d => shortDate(d.date))
  const charges = data.trend.map(d => d.charge || 0)
  const costs = data.trend.map(d => d.cost || 0)
  const revenueLabel = tr('收入')
  const costLabel = tr('成本')
  return {
    grid: { left: 46, right: 16, top: 28, bottom: 28, containLabel: false },
    tooltip: {
      ...tooltipStyle,
      trigger: 'axis',
      formatter: params => {
        const c = params[0], k = params[1]
        return `<div style="font-weight:600;margin-bottom:2px">${c.name}</div>${revenueLabel}: ¥${c.value.toFixed(4)}<br>${costLabel}: ¥${k.value.toFixed(4)}`
      },
    },
    legend: {
      top: 0, right: 0,
      itemWidth: 10, itemHeight: 10, itemGap: 16,
      textStyle: { fontSize: 11, color: '#999' },
    },
    xAxis: {
      type: 'category', data: dates, boundaryGap: true,
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { fontSize: 10, color: '#999', margin: 8 },
    },
    yAxis: {
      type: 'value',
      axisLine: { show: false }, axisTick: { show: false },
      splitLine: { lineStyle: { color: '#f0f0f2', type: 'dashed' } },
      axisLabel: { fontSize: 10, color: '#999', formatter: v => `¥${v}` },
    },
    series: [
      {
        name: revenueLabel, type: 'bar', data: charges,
        barWidth: '35%', barGap: '20%',
        itemStyle: { borderRadius: [3, 3, 0, 0], color: '#7c3aed' },
      },
      {
        name: costLabel, type: 'bar', data: costs,
        barWidth: '35%',
        itemStyle: { borderRadius: [3, 3, 0, 0], color: '#d5d5d5' },
      },
    ],
  }
})

async function load() {
  loading.value = true
  try {
    const res = await getProfitAnalysis({ days: days.value })
    Object.assign(data.summary, res.summary)
    data.by_model = res.by_model; modelPage.value = 1
    data.by_org = res.by_org; orgPage.value = 1
    data.by_channel = res.by_channel || []; channelPage.value = 1
    data.trend = res.trend
  } catch(e) { console.warn("Operation failed:", e) }
  finally { loading.value = false }
}

onMounted(load)
</script>

<style scoped>
/* Danger text — only used for negative values */
.text-danger { color: var(--color-danger); }
.card-sub { font-size: 12px; color: var(--color-text-secondary); margin-top: 4px; }

/* Pagination */
.page-nav {
  display: flex; align-items: center; justify-content: center; gap: 12px;
  padding: 12px 0; border-top: 1px solid var(--color-border-light);
}
.page-btn {
  width: 28px; height: 28px; border-radius: 6px;
  border: 1px solid var(--color-border); background: #fff;
  color: var(--color-text-muted); cursor: pointer; font-size: 13px;
  display: flex; align-items: center; justify-content: center;
  transition: all var(--transition-fast);
}
.page-btn:hover:not(:disabled) { background: var(--color-bg-hover); color: var(--color-text-primary); }
.page-btn:disabled { opacity: 0.3; cursor: default; }
.page-info { font-size: 12px; color: var(--color-text-muted); font-family: var(--font-mono); }

/* Cell helpers */
.cell-mono { font-family: var(--font-mono); font-size: 12px; font-weight: 500; }

@media (max-width: 768px) {
  .grid-2 { grid-template-columns: 1fr; }
}
</style>
