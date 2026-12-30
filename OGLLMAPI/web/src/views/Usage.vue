<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h1 class="page-title">使用记录</h1>
        <p class="page-desc">全维度调用量与失败定位分析</p>
      </div>
      <div class="header-actions">
        <input v-model="filter.search" class="search-input" placeholder="搜索模型/请求ID/错误"
          @keyup.enter="load" />
        <div class="period-tabs">
          <button v-for="opt in usagePeriodOptions"
            :key="opt.value" class="period-btn" :class="{ active: filter.days === opt.value && !customRangeActive }"
            @click="setPeriod(opt.value)">{{ opt.label }}</button>
        </div>
        <button class="btn btn-ghost" @click="goAnalytics">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg>
          图表分析
        </button>
        <button class="btn btn-ghost" @click="handleExport">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
          导出
        </button>
      </div>
    </div>

    <!-- Summary Cards -->
    <div class="metrics-row">
      <div class="metric-card">
        <div class="metric-top">
          <svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>
          <span class="metric-label">请求数</span>
        </div>
        <div class="metric-value cyan">{{ displayRequestCount.toLocaleString() }}</div>
        <div class="metric-sub">{{ requestCountHint }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-top">
          <svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20 6L9 17l-5-5"/></svg>
          <span class="metric-label">成功数</span>
        </div>
        <div class="metric-value green">{{ summary.success_count.toLocaleString() }}</div>
        <div class="metric-sub">进行中 {{ summary.running_count || 0 }} 条</div>
      </div>
      <div class="metric-card">
        <div class="metric-top">
          <svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
          <span class="metric-label">失败数</span>
        </div>
        <div class="metric-value rose">{{ summary.failed_count.toLocaleString() }}</div>
        <div class="metric-sub">错误与超时</div>
      </div>
      <div class="metric-card">
        <div class="metric-top">
          <span class="metric-label">平均总耗时</span>
        </div>
        <div class="metric-value cyan">{{ summary.avg_latency_ms > 0 ? `${summary.avg_latency_ms.toFixed(0)}ms` : '--' }}</div>
        <div class="metric-sub">从接收到响应完成</div>
      </div>
    </div>

    <div v-if="drillActive" class="drill-bar">
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.5" y2="16.5"/></svg>
      <span class="drill-text">{{ drillText }}</span>
      <button class="drill-clear" type="button" @click="clearDrill">清除筛选</button>
    </div>

    <div class="table-card">
      <div class="table-card-header">
        <div class="usage-tabs">
          <button class="usage-tab" :class="{ active: activeTab === 'success' }" @click="switchTab('success')">
            请求日志
            <span class="usage-tab-count">{{ totalCount }}</span>
          </button>
          <button class="usage-tab" :class="{ active: activeTab === 'failed' }" @click="switchTab('failed')">
            失败日志
            <span class="usage-tab-count">{{ failedTotalCount }}</span>
          </button>
        </div>
        <div class="table-header-actions">
          <button class="insight-trigger" :class="{ active: failureInsightCount > 0 }" @click="showErrorInsights">
            <el-icon><DataAnalysis /></el-icon>
            <span>异常分析</span>
            <span class="insight-trigger-badge">{{ failureInsightCount }}</span>
          </button>
        </div>
      </div>

      <div v-show="activeTab === 'success'" style="overflow-x: auto">
        <TableSkeleton v-if="loading" :rows="6" :columns="[1.5, 1.4, 1, 1, 1, 1, 0.6]" />
        <table v-else class="data-table usage-success-table">
          <thead>
            <tr>
              <th>模型</th>
              <th v-if="userStore.isAdmin">用户 / 密钥</th>
              <th v-else>密钥</th>
              <th class="center">{{ userStore.isSuperAdmin ? '收入 / 成本' : '消耗' }}</th>
              <th v-if="userStore.isSuperAdmin" class="right">利润</th>
              <th class="center">总耗时</th>
              <th class="center">时间</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in logs" :key="row.id" class="data-row" @click="showDetail(row)" style="cursor:pointer">
              <!-- Model + Type -->
              <td>
                <div class="usage-model-cell">
                  <span class="cell-name usage-model-name">{{ row.model }}</span>
                  <span class="usage-tag">{{ row.request_type }}</span>
                  <span
                    v-if="userStore.isSuperAdmin && row.actual_channel_name"
                    class="usage-channel-tag"
                    :title="`实际渠道：${row.actual_channel_name}`"
                  >{{ row.actual_channel_name }}</span>
                </div>
              </td>
              <!-- User / Key -->
              <td v-if="userStore.isAdmin">
                <div style="display:flex; flex-direction:column; gap:2px">
                  <span v-if="row.username" class="cell-name" style="font-size:12px">{{ row.username }}</span>
                  <span v-if="row.key_name" class="cell-muted" style="font-size:11px">{{ row.key_name }}</span>
                </div>
              </td>
              <td v-else>
                <span class="cell-muted" style="font-size:12px">{{ row.key_name || '-' }}</span>
              </td>
              <td class="center">
                <div class="usage-charge-cell">
                  <template v-if="userStore.isSuperAdmin">
                    <span class="cell-mono income">收 ¥{{ row.charge.toFixed(4) }}</span>
                    <span class="cell-mono cost">本 ¥{{ row.cost.toFixed(4) }}</span>
                  </template>
                  <template v-else>
                    <span class="cell-mono">¥{{ row.charge.toFixed(4) }}</span>
                  </template>
                </div>
              </td>
              <td v-if="userStore.isSuperAdmin" class="right">
                <span class="cell-mono profit" :class="profitClass(row)">¥{{ formatProfit(row).toFixed(4) }}</span>
              </td>
              <!-- Total duration -->
              <td class="center">
                <span class="latency-badge">
                  {{ row.latency_ms }}ms
                </span>
              </td>
              <!-- Time -->
              <td class="center">
                <span class="cell-muted usage-time-text">
                  {{ formatTime(row.created_at) }}
                </span>
              </td>
              <!-- Detail -->
              <td>
                <button class="link-btn" @click.stop="showFullDetail(row)">详情</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="activeTab === 'success' && !logs.length && !loading" class="table-empty">暂无请求记录</div>

      <div v-show="activeTab === 'success'" class="table-pagination">
        <el-pagination v-model:current-page="page" :page-size="20" :total="totalCount" layout="prev, pager, next, total"
          @current-change="loadLogs" small />
      </div>

      <div v-show="activeTab === 'failed'" style="overflow-x: auto">
        <TableSkeleton v-if="failedLoading" :rows="6" :columns="[1.5, 1.4, 1.2, 1.8, 1, 0.6]" />
        <table v-else class="data-table">
            <thead>
              <tr>
                <th>模型</th>
                <th v-if="userStore.isAdmin">用户 / 密钥</th>
                <th v-else>密钥</th>
                <th>失败阶段</th>
                <th>错误信息</th>
                <th class="right">时间</th>
                <th></th>
              </tr>
          </thead>
          <tbody>
            <tr v-for="row in failedLogs" :key="row.id" class="data-row" @click="showDetail(row)" style="cursor:pointer">
              <td>
                <div class="usage-model-cell">
                  <span class="cell-name usage-model-name">{{ row.model }}</span>
                  <span class="usage-tag">{{ row.request_type }}</span>
                  <span
                    v-if="userStore.isSuperAdmin && row.actual_channel_name"
                    class="usage-channel-tag"
                    :title="`实际渠道：${row.actual_channel_name}`"
                  >{{ row.actual_channel_name }}</span>
                </div>
              </td>
              <td v-if="userStore.isAdmin">
                <div style="display:flex; flex-direction:column; gap:2px">
                  <span v-if="row.username" class="cell-name" style="font-size:12px">{{ row.username }}</span>
                  <span v-if="row.key_name" class="cell-muted" style="font-size:11px">{{ row.key_name }}</span>
                </div>
              </td>
              <td v-else>
                <span class="cell-muted" style="font-size:12px">{{ row.key_name || '-' }}</span>
              </td>
              <td><span class="cell-muted">{{ row.failure_stage || '—' }}</span></td>
              <td>
                <span class="cell-error">{{ compactErrorMessage(row.error_message) }}</span>
              </td>
              <td class="right">
                <span class="cell-muted" style="font-family:'JetBrains Mono', var(--font-mono); font-size:12px">
                  {{ formatTime(row.created_at) }}
                </span>
              </td>
              <td>
                <button class="link-btn" @click.stop="showFullDetail(row)">详情</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="activeTab === 'failed' && !failedLogs.length && !failedLoading" class="table-empty">
        {{ failedRawTotalCount > 0 ? '当前筛选条件隐藏了失败日志，请尝试重置筛选' : '暂无失败请求' }}
      </div>

      <div v-show="activeTab === 'failed'" class="table-pagination">
        <el-pagination v-model:current-page="failedPage" :page-size="20" :total="failedTotalCount" layout="prev, pager, next, total"
          @current-change="loadFailedLogs" small />
      </div>
    </div>

    <!-- Detail Drawer -->
    <el-drawer v-model="drawerVisible" title="请求详情" size="520px" direction="rtl" class="dark-drawer">
      <div v-if="selected" class="detail-content">
        <!-- 请求链路追踪 -->
        <div class="detail-section">
          <div class="detail-section-title">请求链路</div>
          <div class="trace-timeline">
            <div class="trace-item">
              <div class="trace-dot active"></div>
              <div class="trace-body">
                <div class="trace-label">请求接收</div>
                <div class="trace-time">{{ formatTime(selected.created_at) }}</div>
              </div>
            </div>
            <div class="trace-item">
              <div class="trace-dot active"></div>
              <div class="trace-body">
                <div class="trace-label">{{ userStore.isSuperAdmin ? '请求路由' : '请求处理' }}</div>
                <div class="trace-time">
                  {{ userStore.isSuperAdmin ? routeTraceText() : '已进入执行链路' }}
                </div>
              </div>
            </div>
            <div class="trace-item" v-if="(selected.ttft_ms != null) || (detailData && detailData.ttft_ms != null)">
              <div class="trace-dot active"></div>
              <div class="trace-body">
                <div class="trace-label">首 Token 返回 (TTFT)</div>
                <div class="trace-time">{{ selected.ttft_ms || (detailData && detailData.ttft_ms) }}ms</div>
              </div>
            </div>
            <div class="trace-item">
              <div class="trace-dot" :class="selected.status === 'success' ? 'active' : 'error'"></div>
              <div class="trace-body">
                <div class="trace-label">{{ selected.status === 'success' ? '响应完成' : '请求失败' }}</div>
                <div class="trace-time">总耗时: {{ selected.latency_ms }}ms</div>
              </div>
            </div>
          </div>
        </div>

        <div class="detail-section">
          <div class="detail-row">
            <span class="detail-label">请求 ID</span>
            <code class="detail-code">{{ selected.request_id }}</code>
          </div>
          <div class="detail-row">
            <span class="detail-label">时间</span>
            <span class="detail-value">{{ formatTime(selected.created_at) }}</span>
          </div>
          <div class="detail-row" v-if="selected.key_name">
            <span class="detail-label">密钥</span>
            <span class="detail-value">{{ selected.key_name }}</span>
          </div>
        </div>

        <div class="detail-section">
          <div class="detail-section-title">模型信息</div>
          <div class="detail-row">
            <span class="detail-label">对外模型</span>
            <code class="detail-code">{{ selected.model }}</code>
          </div>
          <div class="detail-row" v-if="userStore.isSuperAdmin && selected.upstream_model">
            <span class="detail-label">上游模型</span>
            <code class="detail-code">{{ selected.upstream_model }}</code>
          </div>
          <div class="detail-row">
            <span class="detail-label">请求类型</span>
            <span class="usage-tag">{{ selected.request_type }}</span>
          </div>
          <div class="detail-row">
            <span class="detail-label">流式</span>
            <span class="detail-value">{{ selected.is_stream ? '是' : '否' }}</span>
          </div>
        </div>

        <div class="detail-section">
          <div class="detail-section-title">计费用量</div>
          <div class="detail-row">
            <span class="detail-label">计费方式</span>
            <span class="detail-value">{{ billingModeText(selected) }}</span>
          </div>
          <template v-if="isTokenBilling(selected)">
            <div class="detail-row">
              <span class="detail-label">输入 Token</span>
              <span class="detail-value">{{ formatUsageCount(usageSource(selected).prompt_tokens) }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">输出 Token</span>
              <span class="detail-value">{{ formatUsageCount(usageSource(selected).completion_tokens) }}</span>
            </div>
            <div class="detail-row" v-if="Number(usageSource(selected).cache_creation_tokens || 0) > 0">
              <span class="detail-label">缓存写入 Token</span>
              <span class="detail-value">{{ formatUsageCount(usageSource(selected).cache_creation_tokens) }}</span>
            </div>
            <div class="detail-row" v-if="Number(usageSource(selected).cache_read_tokens || 0) > 0">
              <span class="detail-label">缓存读取 Token</span>
              <span class="detail-value">{{ formatUsageCount(usageSource(selected).cache_read_tokens) }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">总 Token</span>
              <span class="detail-value highlight">{{ formatUsageCount(usageSource(selected).total_tokens) }}</span>
            </div>
          </template>
          <template v-else-if="isSecondBilling(selected)">
            <div class="detail-row">
              <span class="detail-label">计费时长</span>
              <span class="detail-value highlight">{{ billedSecondsText(selected) }}</span>
            </div>
          </template>
          <template v-else-if="isRequestBilling(selected)">
            <div class="detail-row">
              <span class="detail-label">计费次数</span>
              <span class="detail-value highlight">{{ billedRequestsText(selected) }}</span>
            </div>
          </template>
          <div v-else class="detail-row">
            <span class="detail-label">计费用量</span>
            <span class="detail-value highlight">{{ genericBillingUsageText(selected) }}</span>
          </div>
        </div>

        <div v-if="!isFailedButUncharged(selected)" class="detail-section">
          <div class="detail-section-title">
            {{ selected.status === 'success' || selected.status === 'running'
              ? (userStore.isSuperAdmin ? '结算信息' : '消耗信息')
              : (userStore.isSuperAdmin ? '收费与成本记录' : '收费记录') }}
          </div>
          <div class="detail-row">
            <span class="detail-label">
              {{ selected.status === 'success' || selected.status === 'running'
                ? (userStore.isSuperAdmin ? '用户收入' : '消耗金额')
                : (userStore.isSuperAdmin ? '已记录收入' : '已记录收费') }}
            </span>
            <span class="detail-value">¥{{ Number(selected.charge || 0).toFixed(6) }}</span>
          </div>
          <div class="detail-row" v-if="userStore.isSuperAdmin">
            <span class="detail-label">{{ selected.status === 'success' || selected.status === 'running' ? '供应商成本' : '已记录供应商成本' }}</span>
            <span class="detail-value">¥{{ Number(selected.cost || 0).toFixed(6) }}</span>
          </div>
          <div class="detail-row" v-if="userStore.isSuperAdmin">
            <span class="detail-label">{{ selected.status === 'success' || selected.status === 'running' ? '利润' : '当前利润' }}</span>
            <span class="detail-value" :style="{ color: formatProfit(selected) >= 0 ? '#2563eb' : '#dc2626' }">
              ¥{{ formatProfit(selected).toFixed(6) }}
            </span>
          </div>
          <div class="detail-row" v-if="selected.status !== 'success' && selected.status !== 'running'">
            <span class="detail-label">说明</span>
            <span class="detail-value">{{ settlementSummaryText(selected) }}</span>
          </div>
        </div>

        <div v-else class="detail-section">
          <div class="detail-section-title">结算说明</div>
          <div class="detail-row">
            <span class="detail-label">说明</span>
            <span class="detail-value">{{ settlementSummaryText(selected) }}</span>
          </div>
        </div>

        <div class="detail-section">
          <div class="detail-section-title">性能</div>
          <div class="detail-row">
            <span class="detail-label">总耗时</span>
            <span class="latency-badge">
              {{ selected.latency_ms }}ms
            </span>
          </div>
          <div class="detail-row" v-if="selected.ttft_ms != null || (detailData && detailData.ttft_ms != null)">
            <span class="detail-label">TTFT</span>
            <span class="latency-badge">
              {{ selected.ttft_ms || detailData?.ttft_ms }}ms
            </span>
          </div>
          <div class="detail-row">
            <span class="detail-label">状态</span>
            <span class="status-badge" :class="selected.status">
              <span class="dot"></span>
              {{ statusText(selected.status) }}
            </span>
          </div>
        </div>

        <div v-if="detailData?.task_events?.length" class="detail-section">
          <div class="detail-section-title">轮询告警 / 执行记录</div>
          <div class="trace-timeline">
            <div v-for="event in detailData.task_events" :key="event.id" class="trace-item">
              <div class="trace-dot" :class="event.stage === 'poll_retry' ? 'warn' : 'error'"></div>
              <div class="trace-body">
                <div class="trace-label">{{ event.stage_label || event.stage }}</div>
                <div class="trace-time">{{ formatTime(event.created_at) }}</div>
                <div class="trace-detail">{{ event.error_message }}</div>
              </div>
            </div>
          </div>
        </div>

        <div v-if="selected.status !== 'success' && selected.status !== 'running'" class="detail-section">
          <div class="detail-section-title">失败定位</div>
          <div class="detail-row">
            <span class="detail-label">失败阶段</span>
            <span class="detail-value">{{ selected.failure_stage || '请求失败' }}</span>
          </div>
          <div class="detail-row">
            <span class="detail-label">退款状态</span>
            <span class="detail-value">{{ selected.refund_status || '无需退款' }}</span>
          </div>
          <div class="detail-row" v-if="Number(selected.refund_amount || 0) > 0">
            <span class="detail-label">退款金额</span>
            <span class="detail-value">¥{{ Number(selected.refund_amount || 0).toFixed(4) }}</span>
          </div>
          <div class="detail-row">
            <span class="detail-label">退款说明</span>
            <span class="detail-value">{{ refundDetailText(selected) }}</span>
          </div>
          <div class="detail-row">
            <span class="detail-label">终态</span>
            <span class="detail-value">{{ selected.result_summary || '无结果' }}</span>
          </div>
        </div>

        <div v-if="selected.status !== 'success' && selected.status !== 'running'" class="detail-section">
          <div class="detail-section-title" style="color:#dc2626">错误信息</div>
          <div class="error-box">{{ selected.error_message || '无详细信息' }}</div>
        </div>

        <!-- 请求/响应体 - 仅 super_admin -->
        <div v-if="userStore.isSuperAdmin && detailData" class="detail-section">
          <div class="detail-section-title">请求体</div>
          <div v-if="detailData.request_body" class="code-box">
            <pre>{{ formatJsonSafe(detailData.request_body) }}</pre>
          </div>
          <div v-else class="empty-hint">未记录（需在系统设置中启用 log_request_body）</div>
        </div>

        <div v-if="userStore.isSuperAdmin && detailData" class="detail-section">
          <div class="detail-section-title">响应体</div>
          <div v-if="detailData.response_body" class="code-box">
            <pre>{{ formatJsonSafe(detailData.response_body) }}</pre>
          </div>
          <div v-else class="empty-hint">未记录</div>
        </div>
      </div>
    </el-drawer>

    <el-drawer v-model="insightDrawerVisible" title="异常分析" size="520px" direction="rtl" class="dark-drawer">
      <div class="detail-content">
        <div class="insight-drawer-summary">
          <span class="insight-summary-label">{{ usagePeriodText(filter.days) }}失败请求</span>
          <strong>{{ failureInsightCount.toLocaleString() }}</strong>
          <span class="insight-summary-hint">用于定位高频错误类型和失败集中的模型</span>
        </div>

        <div class="detail-section">
          <div class="detail-section-title section-title-row">
            <span>主要错误分类</span>
            <span class="section-meta">Top 3</span>
          </div>
          <div class="insight-list drawer-insight-list" v-if="errorOverview.by_category.length">
            <div class="insight-item" v-for="item in errorOverview.by_category.slice(0, 3)" :key="item.category">
              <span class="insight-name">{{ item.category }}</span>
              <span class="insight-count">{{ item.count }} 次</span>
            </div>
          </div>
          <div class="insight-empty" v-else>暂无错误分类</div>
        </div>

        <div class="detail-section">
          <div class="detail-section-title section-title-row">
            <span>失败最多模型</span>
            <span class="section-meta">Top 3</span>
          </div>
          <div class="insight-list drawer-insight-list" v-if="errorOverview.by_model.length">
            <div class="insight-item" v-for="item in errorOverview.by_model.slice(0, 3)" :key="item.model">
              <div class="insight-main">
                <span class="insight-name">{{ item.model }}</span>
                <span class="insight-sub">{{ item.top_error_category || '请求异常' }}</span>
              </div>
              <span class="insight-count">{{ item.error_count }} 次</span>
            </div>
          </div>
          <div class="insight-empty" v-else>暂无失败模型</div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getUsageSummary, getUsageList, getUsageCount, getUsageDetail, exportUsage, getErrorAnalysis } from '../api'
import { useUserStore } from '../stores/user'
import TableSkeleton from '../components/TableSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'
import {
  USAGE_PERIOD_OPTIONS,
  buildUsageDateParams,
  buildUsageErrorAnalysisParams,
  buildUsageSummaryParams,
  parseUsageDaysParam,
  usagePeriodText,
} from '../utils/usage-filters'

const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const usagePeriodOptions = USAGE_PERIOD_OPTIONS
const filter = reactive({
  days: 'all',
  search: '',
  model_filter: '',
  min_tokens: undefined,
  max_tokens: undefined,
  key_filter: '',
  // 使用分析页下钻条件
  org_id: '',
  org_name: '',
  user_id: '',
  username: '',
  start_date: '',
  end_date: '',
})
const summary = ref({
  total_requests: 0,
  total_tokens: 0,
  success_count: 0,
  failed_count: 0,
  running_count: 0,
  success_rate: 0,
  avg_latency_ms: 0,
  period: '',
})
const errorOverview = ref({ by_category: [], by_model: [] })
const logs = ref([])
const failedLogs = ref([])
const loading = ref(false)
const failedLoading = ref(false)
const activeTab = ref('success')
const page = ref(1)
const failedPage = ref(1)
const totalCount = ref(0)
const failedTotalCount = ref(0)
const failedRawTotalCount = ref(0)
const drawerVisible = ref(false)
const insightDrawerVisible = ref(false)
const selected = ref(null)
const detailData = ref(null)

function statusText(status) {
  if (status === 'success') return '成功'
  if (status === 'running') return '进行中'
  if (status === 'timeout') return '超时'
  return '失败'
}

const displayRequestCount = computed(() =>
  Number(summary.value.success_count || 0) + Number(summary.value.failed_count || 0)
)

const requestCountHint = computed(() => {
  const periodText = usagePeriodText(filter.days)
  const runningCount = Number(summary.value.running_count || 0)
  return runningCount > 0
    ? `${periodText} · 已完成请求，另有 ${runningCount} 条进行中`
    : `${periodText} · 已完成请求`
})

const failureInsightCount = computed(() => Number(summary.value.failed_count || 0))

function formatNumber(n) {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M'
  if (n >= 1_000) return (n / 1_000).toFixed(1) + 'K'
  return n.toString()
}

function formatTime(value) {
  return formatServerDateTime(value) || '--'
}

function formatProfit(row) {
  return Number(row?.charge || 0) - Number(row?.cost || 0)
}
function profitClass(row) {
  const profit = formatProfit(row)
  if (profit > 0) return 'positive'
  if (profit < 0) return 'negative'
  return 'neutral'
}
function isFailedButUncharged(row) {
  return row?.status !== 'success' && row?.status !== 'running' && row?.refund_status === '未收费'
}
function formatPercent(value) {
  const ratio = Number(value || 0)
  return `${(ratio * 100).toFixed(1)}%`
}

function usageSource(row) {
  if (detailData.value?.id && row?.id && detailData.value.id === row.id) {
    return { ...row, ...detailData.value }
  }
  return row || {}
}

function billingMode(row) {
  const source = usageSource(row)
  const mode = String(source.pricing_mode_snapshot || '').toLowerCase()
  const unit = String(source.billing_unit || '').toLowerCase()
  if (mode === 'tiered_second') return 'tiered_second'
  if (mode === 'second' || unit === 'second') return 'second'
  if (mode === 'request' || unit === 'request') return 'request'
  if (mode === 'token' || unit === 'token') return 'token'
  if (Number(source.billed_seconds || 0) > 0) return 'second'
  if (Number(source.billed_requests || 0) > 0) return 'request'
  return 'token'
}

function billingModeText(row) {
  const mode = billingMode(row)
  if (mode === 'tiered_second') return '阶梯按秒'
  if (mode === 'second') return '按秒'
  if (mode === 'request') return '按次'
  return '按 Token'
}

function isTokenBilling(row) {
  return billingMode(row) === 'token'
}

function isSecondBilling(row) {
  return ['second', 'tiered_second'].includes(billingMode(row))
}

function isRequestBilling(row) {
  return billingMode(row) === 'request'
}

function formatUsageCount(value) {
  return Number(value || 0).toLocaleString()
}

function billedSecondsText(row) {
  const seconds = Number(usageSource(row).billed_seconds || 0)
  return `${formatUsageCount(seconds)} 秒`
}

function billedRequestsText(row) {
  const source = usageSource(row)
  const requests = Number(source.billed_requests || 0) || (source.status === 'success' ? 1 : 0)
  return `${formatUsageCount(requests)} 次`
}

function genericBillingUsageText(row) {
  const source = usageSource(row)
  if (Number(source.billed_seconds || 0) > 0) return billedSecondsText(row)
  if (Number(source.billed_requests || 0) > 0) return billedRequestsText(row)
  return formatUsageCount(source.total_tokens)
}

function routeTraceText() {
  const channelName = selected.value?.actual_channel_name || detailData.value?.actual_channel_name
  if (channelName) return `实际渠道: ${channelName}`
  return `供应商 ID: ${selected.value?.channel_id || detailData.value?.channel_id || '-'}`
}

function refundDetailText(row) {
  const status = row?.refund_status || ''
  const charge = Number(row?.charge || 0)
  const refundAmount = Number(row?.refund_amount || 0)
  if (status === '已退款') {
    return refundAmount > 0 ? `已退款 ¥${refundAmount.toFixed(4)}` : '已退款'
  }
  if (status === '待退款') {
    return charge > 0 ? `本次已收费 ¥${charge.toFixed(4)}，当前处于待退款状态` : '当前处于待退款状态'
  }
  if (status === '未退款') {
    return charge > 0 ? `本次已收费 ¥${charge.toFixed(4)}，当前未退款` : '当前未退款'
  }
  if (status === '未收费') {
    return '本次未收费，因此无需退款'
  }
  return '暂无退款信息'
}

function settlementSummaryText(row) {
  if (isFailedButUncharged(row)) {
    return '本次请求失败后未发生实际收费，因此无需退款，也不展示收入、成本、利润'
  }
  const charge = Number(row?.charge || 0)
  const cost = Number(row?.cost || 0)
  const refundStatus = row?.refund_status || ''
  const refundAmount = Number(row?.refund_amount || 0)

  if (charge <= 0 && cost <= 0) {
    return '当前未记录收费与供应商成本'
  }
  if (refundStatus === '已退款') {
    return refundAmount > 0
      ? `这里展示的是原始记账结果；本次收费已退款 ¥${refundAmount.toFixed(4)}`
      : '这里展示的是原始记账结果；本次收费已完成退款'
  }
  if (charge > 0) {
    return '这里展示的是当前记账结果，不代表已完成退款；是否退款以下方“退款说明”为准'
  }
  if (cost > 0) {
    return '当前仅记录了供应商成本，平台侧未记录用户收费'
  }
  return '这里展示的是当前记账结果；退款状态以下方“退款说明”为准'
}

function formatJsonSafe(str) {
  try {
    return JSON.stringify(JSON.parse(str), null, 2)
  } catch {
    return str
  }
}

function compactErrorMessage(message) {
  const text = String(message || '').trim()
  if (!text) return '无详细错误信息'
  if (text.includes('ReadTimeout')) return '请求超时'
  if (text.includes("404 Not Found") && text.includes('/v1/images/generations')) return '图片接口地址错误'
  if (text.includes('上游已确认视频生成失败')) return '上游确认任务失败'
  if (text.length <= 36) return text
  return `${text.slice(0, 36)}...`
}

function buildFilterParams(statusOverride = null, customPage = null, customPageSize = 20) {
  const params = { page: customPage ?? page.value, page_size: customPageSize }
  if (filter.start_date && filter.end_date) {
    params.start_date = filter.start_date
    params.end_date = filter.end_date
  } else {
    Object.assign(params, buildUsageDateParams(filter.days))
  }

  if (filter.search) params.search = filter.search
  if (statusOverride) params.status_filter = statusOverride
  if (filter.model_filter) params.model_filter = filter.model_filter
  if (filter.key_filter) params.api_key_id = filter.key_filter
  if (filter.min_tokens != null) params.min_tokens = filter.min_tokens
  if (filter.max_tokens != null) params.max_tokens = filter.max_tokens
  if (filter.org_id) params.org_id = filter.org_id
  if (filter.user_id) params.user_id = filter.user_id
  return params
}

function buildScopedSummaryParams() {
  const params = filter.start_date && filter.end_date
    ? { start_date: filter.start_date, end_date: filter.end_date }
    : buildUsageSummaryParams(filter.days)
  if (filter.org_id) params.org_id = filter.org_id
  if (filter.user_id) params.user_id = filter.user_id
  return params
}

async function load() {
  page.value = 1
  failedPage.value = 1
  try { summary.value = await getUsageSummary(buildScopedSummaryParams()) } catch(e) { console.warn("Operation failed:", e) }
  try {
    const data = await getErrorAnalysis(buildUsageErrorAnalysisParams(filter.days))
    errorOverview.value = {
      by_category: Array.isArray(data?.by_category) ? data.by_category : [],
      by_model: Array.isArray(data?.by_model) ? data.by_model.filter(item => Number(item.error_count || 0) > 0) : [],
    }
  } catch(e) { console.warn("Operation failed:", e) }
  await Promise.all([loadLogs(), loadFailedLogs()])
}

async function loadLogs() {
  loading.value = true
  try {
    const params = buildFilterParams('success')
    const [logsResult, countResult] = await Promise.all([
      getUsageList(params),
      getUsageCount(params),
    ])
    logs.value = logsResult
    totalCount.value = countResult.total || 0
  } finally { loading.value = false }
}

async function loadFailedLogs() {
  failedLoading.value = true
  try {
    const params = buildFilterParams('failed', failedPage.value, 20)
    const rawCountParams = { ...buildFilterParams('failed', 1, 1) }
    delete rawCountParams.search
    delete rawCountParams.model_filter
    delete rawCountParams.api_key_id
    delete rawCountParams.min_tokens
    delete rawCountParams.max_tokens
    const [logsResult, countResult, rawCountResult] = await Promise.all([
      getUsageList(params),
      getUsageCount(params),
      getUsageCount(rawCountParams),
    ])
    failedLogs.value = logsResult
    failedTotalCount.value = countResult.total || 0
    failedRawTotalCount.value = rawCountResult.total || 0
  } finally { failedLoading.value = false }
}

function switchTab(tab) {
  activeTab.value = tab
}

function showDetail(row) {
  selected.value = row
  detailData.value = null
  drawerVisible.value = true
  loadDetail(row.id)
}

function showFullDetail(row) {
  showDetail(row)
}

function showErrorInsights() {
  insightDrawerVisible.value = true
}

async function loadDetail(id) {
  try {
    detailData.value = await getUsageDetail(id)
  } catch(e) { console.warn("Operation failed:", e) }
}

function handleExport() {
  const params = buildScopedSummaryParams()
  if (filter.model_filter) params.model = filter.model_filter
  exportUsage(params)
}

// ── 使用分析下钻 ──
const customRangeActive = computed(() => Boolean(filter.start_date && filter.end_date))
const drillActive = computed(() =>
  Boolean(filter.org_id || filter.user_id || customRangeActive.value || filter.model_filter && filter.model_filter !== '')
)
function fmtRangeDate(iso) {
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return iso
  const p = n => String(n).padStart(2, '0')
  return `${dt.getFullYear()}-${p(dt.getMonth() + 1)}-${p(dt.getDate())}`
}
const drillText = computed(() => {
  const parts = []
  if (filter.org_id) parts.push(`组织：${filter.org_name || (filter.org_id === 'personal' ? '个人用户' : filter.org_id)}`)
  if (filter.user_id) parts.push(`用户：${filter.username || filter.user_id}`)
  if (filter.model_filter) parts.push(`模型：${filter.model_filter}`)
  if (customRangeActive.value) parts.push(`${fmtRangeDate(filter.start_date)} ~ ${fmtRangeDate(filter.end_date)}`)
  return `已筛选：${parts.join(' · ')}`
})
function clearDrill() {
  filter.org_id = ''
  filter.org_name = ''
  filter.user_id = ''
  filter.username = ''
  filter.start_date = ''
  filter.end_date = ''
  filter.model_filter = ''
  router.replace({ query: { ...route.query, org_id: undefined, org_name: undefined, user_id: undefined, username: undefined, start_date: undefined, end_date: undefined, model: undefined } })
  load()
}
function setPeriod(value) {
  filter.days = value
  filter.start_date = ''
  filter.end_date = ''
  load()
}
function goAnalytics() {
  router.push({ path: '/usage-analytics', query: { period: filter.days } })
}

function applyRouteFilters() {
  const { days, period, search, model, key, org_id, org_name, user_id, username, start_date, end_date } = route.query
  if (typeof search === 'string') filter.search = search
  if (typeof model === 'string') filter.model_filter = model
  if (typeof key === 'string') filter.key_filter = key
  if (typeof days === 'string' || typeof period === 'string') {
    filter.days = parseUsageDaysParam(period ?? days)
  }
  if (typeof org_id === 'string' && org_id) {
    filter.org_id = org_id
    filter.org_name = typeof org_name === 'string' ? org_name : ''
  }
  if (typeof user_id === 'string' && user_id) {
    filter.user_id = user_id
    filter.username = typeof username === 'string' ? username : ''
  }
  if (typeof start_date === 'string' && typeof end_date === 'string' && start_date && end_date) {
    filter.start_date = start_date
    filter.end_date = end_date
  }
}

onMounted(() => {
  applyRouteFilters()
  load()
})
</script>

<style scoped>
/* ── Usage — Light ── */
.page { }

.page-header { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: 16px; }
.page-title { font-size: 20px; font-weight: 700; color: var(--color-text-primary); margin: 0; }
.page-desc { font-size: 13px; color: var(--color-text-muted); margin-top: 2px; }
.header-actions { display: flex; gap: 6px; align-items: center; }

.drill-bar {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 14px; margin-bottom: 14px;
  background: #f5f3ff; border: 1px solid #ddd6fe; border-radius: 10px;
  color: #6d28d9; font-size: 13px;
}
.drill-bar svg { flex-shrink: 0; opacity: 0.7; }
.drill-text { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.drill-clear {
  border: none; background: transparent; cursor: pointer;
  color: #7c3aed; font-size: 12px; padding: 2px 8px;
  border-radius: 6px; white-space: nowrap;
}
.drill-clear:hover { background: #ede9fe; }

.usage-tabs {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.usage-tab {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 34px;
  padding: 0 14px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.12s;
}
.usage-tab:hover { border-color: var(--color-primary); color: var(--color-primary); }
.usage-tab.active {
  background: var(--sidebar-item-active-bg);
  color: var(--color-primary);
  border-color: rgba(124,58,237,0.18);
}
.usage-tab-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: rgba(148,163,184,0.12);
  font-size: 11px;
  font-family: var(--font-mono);
}
.usage-tab.active .usage-tab-count {
  background: rgba(124,58,237,0.12);
}

/* Search */
.search-input {
  height: 32px; width: 200px; padding: 0 10px;
  border: 1px solid var(--color-border); border-radius: 6px;
  font-size: 12.5px; color: var(--color-text-primary); background: #fff; outline: none;
  font-family: var(--font-sans); transition: border-color 0.12s;
}
.search-input::placeholder { color: var(--color-text-muted); }
.search-input:focus { border-color: var(--color-primary); }

/* Period tabs */
.period-tabs {
  display: flex; gap: 0;
  border: 1px solid var(--color-border); border-radius: 6px; overflow: hidden;
}
.period-btn {
  padding: 5px 12px; border: none; background: #fff;
  color: var(--color-text-secondary); font-size: 12px; font-weight: 500; cursor: pointer;
  font-family: var(--font-sans); transition: all 0.12s;
  border-right: 1px solid var(--color-border);
}
.period-btn:last-child { border-right: none; }
.period-btn.active { background: var(--color-primary); color: #fff; font-weight: 600; }
.period-btn:hover:not(.active) { background: var(--color-bg-hover); }

/* Buttons */
.btn {
  display: inline-flex; align-items: center; gap: 5px;
  height: 32px; padding: 0 12px; border-radius: 6px;
  font-size: 12px; font-weight: 500; border: 1px solid var(--color-border); cursor: pointer;
  transition: all 0.12s; white-space: nowrap; font-family: var(--font-sans);
  background: #fff; color: var(--color-text-secondary);
}
.btn:hover { border-color: var(--color-primary); color: var(--color-primary); }
.btn:disabled { opacity: 0.4; cursor: not-allowed; }
.btn-ghost { background: #fff; color: var(--color-text-secondary); border: 1px solid var(--color-border); }
.btn-ghost:hover:not(:disabled) { border-color: var(--color-primary); color: var(--color-primary); }

/* Metrics row */
.metrics-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 14px; }
.metric-top { display: inline-flex; align-items: center; gap: 5px; line-height: 1; }
.metric-icon { width: 14px; height: 14px; flex-shrink: 0; color: var(--color-text-muted); display: block; }

/* Failure overview */
.table-header-actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  min-width: 0;
}
.insight-trigger {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 32px;
  padding: 0 10px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  font-family: var(--font-sans);
  white-space: nowrap;
  cursor: pointer;
  transition: all 0.12s;
}
.insight-trigger:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.insight-trigger.active {
  border-color: rgba(124, 58, 237, 0.55);
  background: #fbf8ff;
  color: var(--color-primary);
}
.insight-trigger :deep(.el-icon) {
  font-size: 15px;
}
.insight-trigger-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: rgba(148,163,184,0.12);
  color: var(--color-text-muted);
  font-size: 11px;
  font-family: var(--font-mono);
  font-weight: 700;
}
.insight-trigger.active .insight-trigger-badge {
  background: rgba(124,58,237,0.12);
  color: var(--color-primary);
}
.insight-drawer-summary {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 0 0 16px;
  border-bottom: 1px solid var(--color-border-light);
}
.insight-drawer-summary strong {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 32px;
  line-height: 1.1;
}
.insight-summary-label {
  color: var(--color-text-muted);
  font-size: 12px;
}
.insight-summary-hint {
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.6;
}
.section-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.section-meta {
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 500;
}
.insight-list {
  display: flex;
  flex-direction: column;
}
.drawer-insight-list {
  border: 1px solid var(--color-border-light);
  border-radius: 6px;
  overflow: hidden;
}
.insight-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border-light);
}
.insight-item:last-child {
  border-bottom: none;
}
.insight-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.insight-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
  min-width: 0;
  overflow-wrap: anywhere;
}
.insight-sub {
  font-size: 11px;
  color: var(--color-text-muted);
}
.insight-count {
  flex-shrink: 0;
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  font-family: var(--font-mono);
}
.insight-empty {
  padding: 16px;
  border: 1px solid var(--color-border-light);
  border-radius: 6px;
  font-size: 12px;
  color: var(--color-text-muted);
}

/* Table card header */
.table-card-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 16px; border-bottom: 1px solid var(--color-border-light);
}
.table-title { font-size: 14px; font-weight: 600; color: var(--color-text-primary); margin: 0; }

/* Usage cells */
.text-muted { color: var(--color-text-muted); font-size: 12px; }

.usage-model-cell {
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  min-width: 0;
}
.usage-model-name {
  font-family: 'JetBrains Mono', var(--font-mono);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.usage-tag {
  display: inline-flex; align-items: center; padding: 1px 6px;
  font-size: 10px; font-weight: 500; border-radius: 3px;
  background: var(--color-bg-page); color: var(--color-text-muted);
  border: 1px solid var(--color-border-light); font-family: var(--font-mono);
}
.usage-channel-tag {
  display: inline-flex; align-items: center; max-width: 120px;
  padding: 1px 6px; border-radius: 3px; border: 1px solid #99f6e4;
  background: #f0fdfa; color: #0f766e; font-size: 10px; font-weight: 600;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

/* Duration */
.usage-charge-cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
}

.latency-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 70px;
  font-size: 12px;
  font-family: var(--font-mono);
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 4px;
  color: var(--color-text-secondary);
  background: var(--color-bg-page);
  border: 1px solid var(--color-border-light);
}

.usage-time-text {
  font-family: 'JetBrains Mono', var(--font-mono);
  font-size: 12px;
}

/* Link button */
.link-btn {
  background: none; border: none; color: var(--color-primary);
  font-size: 12px; font-weight: 500; cursor: pointer;
  font-family: var(--font-sans);
}
.link-btn:hover { text-decoration: underline; }
.cell-mono.income { color: #059669; }
.cell-mono.cost { color: #dc2626; }
.cell-mono.profit.positive { color: #2563eb; }
.cell-mono.profit.negative { color: #dc2626; }
.cell-mono.profit.neutral { color: var(--color-text-muted); }

/* Detail drawer */
.detail-content { padding: 0; }
.detail-section { padding: 14px 0; border-bottom: 1px solid var(--color-border-light); }
.detail-section:last-child { border-bottom: none; }
.detail-section-title { font-size: 12px; font-weight: 600; color: var(--color-text-primary); margin-bottom: 10px; }
.detail-row { display: flex; align-items: center; justify-content: space-between; padding: 5px 0; }
.detail-label { font-size: 13px; color: var(--color-text-muted); flex-shrink: 0; margin-right: 10px; }
.detail-value { font-size: 13px; color: var(--color-text-primary); font-weight: 600; font-family: var(--font-mono); }
.detail-value.highlight { color: var(--color-primary); }
.detail-code {
  font-size: 11px; font-family: var(--font-mono);
  background: var(--color-bg-page); padding: 2px 8px; border-radius: 4px;
  color: var(--color-text-primary); max-width: 100%; overflow-x: auto;
  text-overflow: ellipsis; white-space: nowrap;
}

/* Code & error boxes */
.code-box {
  background: #1e1e2e; border-radius: 6px; padding: 14px 16px;
  max-height: min(300px, 50vh); overflow: auto;
}
.code-box pre { margin: 0; font-size: 11px; font-family: var(--font-mono); line-height: 1.6; white-space: pre-wrap; color: #cdd6f4; }
.error-box {
  background: #fef2f2; border: 1px solid #fecaca;
  border-radius: 6px; padding: 12px 14px; font-size: 12px; color: #dc2626;
  overflow-wrap: break-word; line-height: 1.6;
}
.empty-hint { font-size: 12px; color: var(--color-text-muted); padding: 8px 0; }

/* Trace timeline */
.trace-timeline { position: relative; }
.trace-item { display: flex; align-items: flex-start; gap: 12px; padding: 8px 0; position: relative; }
.trace-item:not(:last-child)::before {
  content: ''; position: absolute; left: 5px; top: 22px; bottom: -2px;
  width: 1px; background: var(--color-border-light);
}
.trace-dot {
  width: 12px; height: 12px; border-radius: 50%; flex-shrink: 0;
  margin-top: 3px; background: var(--color-border); position: relative; z-index: 1;
}
.trace-dot.active { background: var(--color-primary); }
.trace-dot.warn { background: #d97706; }
.trace-dot.error { background: #dc2626; }
.trace-body { flex: 1; min-width: 0; }
.trace-label { font-size: 13px; font-weight: 600; color: var(--color-text-primary); }
.trace-time { font-size: 11px; color: var(--color-text-muted); margin-top: 2px; font-family: var(--font-mono); }
.trace-detail { font-size: 12px; line-height: 1.6; color: var(--color-text-secondary); margin-top: 4px; }

/* Drawer overrides */
:deep(.el-drawer) { background: #fff !important; border-left: 1px solid var(--color-border); }
:deep(.el-drawer__header) { color: var(--color-text-primary) !important; border-bottom: 1px solid var(--color-border-light); margin-bottom: 0; padding: 14px 20px; }
:deep(.el-drawer__title) { color: var(--color-text-primary) !important; font-weight: 700; }
:deep(.el-drawer__body) { padding: 20px; }
:deep(.el-loading-mask) { background: rgba(255,255,255,0.8) !important; }

/* Filter element overrides */
:deep(.el-input__wrapper) {
  background: #fff !important; box-shadow: 0 0 0 1px var(--color-border) inset !important; border-radius: 6px;
}
:deep(.el-input__inner) { color: var(--color-text-primary) !important; }
:deep(.el-input__inner::placeholder) { color: var(--color-text-muted) !important; }

/* Mobile */
@media (max-width: 768px) {
  .metrics-row { grid-template-columns: repeat(2, 1fr); }
  .table-card-header { align-items: flex-start; gap: 10px; }
  .table-header-actions { flex-direction: column; align-items: flex-end; gap: 8px; }
  .table-card { overflow-x: auto; }
  :deep(.el-drawer) { width: 100% !important; }
  .header-actions { flex-wrap: wrap; }
}
</style>
