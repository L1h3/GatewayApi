<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">调用分析</h2>
        <p class="page-desc">API 请求错误分布与趋势分析</p>
      </div>
      <div class="header-actions">
        <el-date-picker v-model="dateRange" type="daterange" range-separator="至"
          start-placeholder="开始日期" end-placeholder="结束日期" size="small"
          :shortcuts="dateShortcuts" @change="load" />
      </div>
    </div>

    <!-- 概览指标 -->
    <div class="grid-3" style="margin-bottom:20px">
      <div class="metric-card">
        <div class="metric-icon-row">
          <div class="metric-icon" :class="stats.error_total > 0 ? 'rose' : 'muted'">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
          </div>
          <div class="metric-value" :class="stats.error_total > 0 ? 'text-rose' : 'text-muted'">{{ stats.error_total }}</div>
        </div>
        <div class="metric-label">错误总数</div>
      </div>
      <div class="metric-card">
        <div class="metric-icon-row">
          <div class="metric-icon" :class="stats.error_rate > 0.1 ? 'rose' : 'cyan'">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>
          </div>
          <div class="metric-value" :class="stats.error_rate > 0.1 ? 'text-rose' : 'text-cyan'">
            {{ (stats.error_rate * 100).toFixed(2) }}%
          </div>
        </div>
        <div class="metric-label">错误率</div>
      </div>
      <div class="metric-card">
        <div class="metric-icon-row">
          <div class="metric-icon purple">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
          </div>
          <div class="metric-value" style="color:var(--color-primary)">{{ stats.total_requests || 0 }}</div>
        </div>
        <div class="metric-label">总请求数</div>
      </div>
    </div>

    <!-- 健康状态提示（无错误时不显示） -->

    <!-- 错误分类 -->
    <div class="tech-card" style="margin-bottom:20px">
      <div class="card-header"><h3>错误分类</h3></div>
      <div class="card-body-pad">
        <div v-if="stats.by_category && stats.by_category.length" class="category-grid">
          <div v-for="item in stats.by_category" :key="item.category" class="category-item">
            <div class="category-left">
              <span class="error-category-tag" :class="categoryClass(item.category)">{{ item.category }}</span>
            </div>
            <div class="category-right">
              <span class="category-count">{{ item.count }}</span>
              <span class="category-pct">{{ stats.error_total ? Math.round(item.count / stats.error_total * 100) : 0 }}%</span>
            </div>
            <div class="category-bar-track">
              <div class="category-bar-fill" :class="categoryClass(item.category)"
                :style="{ width: (stats.error_total ? Math.round(item.count / stats.error_total * 100) : 0) + '%' }"></div>
            </div>
          </div>
        </div>
        <div v-else class="empty-hint">该时段内无错误记录</div>
      </div>
    </div>

    <!-- 按模型统计 -->
    <div class="tech-card">
      <div class="card-header"><h3>按模型统计</h3></div>
      <div class="card-body">
        <div class="table-card">
          <TableSkeleton v-if="loading" :rows="6" :columns="[1.3, 1, 1, 1, 1.4, 1.2]" />
          <table v-else class="data-table">
            <thead>
              <tr>
                <th>模型</th>
                <th class="right">总请求</th>
                <th class="right">错误数</th>
                <th class="right">错误率</th>
                <th>主要错误原因</th>
                <th>最后错误时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in modelRows" :key="row.model" class="data-row">
                <td><span class="cell-name">{{ row.model }}</span></td>
                <td class="right">{{ row.total_count }}</td>
                <td class="right">
                  <span :class="row.error_count > 0 ? 'text-rose' : 'text-muted'" style="font-weight:600">
                    {{ row.error_count }}
                  </span>
                </td>
                <td class="right">
                  <span class="cell-mono" :class="row.rate > 0.1 ? 'text-rose' : ''">
                    {{ (row.rate * 100).toFixed(2) }}%
                  </span>
                </td>
                <td>
                  <div v-if="row.error_count > 0 && row.top_error_category" class="model-error-reason">
                    <span class="error-category-tag sm" :class="categoryClass(row.top_error_category)">{{ row.top_error_category }}</span>
                  </div>
                  <span v-else class="text-muted">—</span>
                </td>
                <td>
                  <span v-if="row.last_error_at" class="cell-muted">{{ formatTime(row.last_error_at) }}</span>
                  <span v-else class="text-muted">—</span>
                </td>
              </tr>
              <tr v-if="!modelRows.length && !loading">
                <td colspan="6" class="table-empty">该时段内无请求记录</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="tech-card" style="margin-top:20px">
      <div class="card-header">
        <h3>异步任务错误</h3>
        <span class="text-muted">共 {{ stats.task_error_total || 0 }} 条</span>
      </div>
      <div class="card-body">
        <div class="table-card">
          <TableSkeleton v-if="loading" :rows="6" :columns="[1.3, 1, 1, 1, 1.8, 1.2]" />
          <table v-else class="data-table">
            <thead>
              <tr>
                <th>模型</th>
                <th>任务类型</th>
                <th>阶段</th>
                <th>错误码</th>
                <th>错误信息</th>
                <th>时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in taskErrors" :key="row.id" class="data-row">
                <td><span class="cell-name">{{ row.model_name || '-' }}</span></td>
                <td><span class="text-muted">{{ row.task_type }}</span></td>
                <td><span class="error-category-tag sm">{{ row.stage }}</span></td>
                <td><span class="cell-mono">{{ row.error_code || '—' }}</span></td>
                <td><span class="text-rose">{{ row.error_message }}</span></td>
                <td><span class="cell-muted">{{ formatTime(row.created_at) }}</span></td>
              </tr>
              <tr v-if="!taskErrors.length && !loading">
                <td colspan="6" class="table-empty">暂无异步任务错误</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { getErrorAnalysis } from '../api'
import TableSkeleton from '../components/TableSkeleton.vue'
import { parseServerDateTime } from '../utils/datetime'

const loading = ref(false)
const _defaultRange = (() => { const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 6); return [s, e] })()
const dateRange = ref(_defaultRange)
const stats = reactive({
  error_total: 0, error_rate: 0, total_requests: 0,
  by_model: [], by_category: [], task_error_total: 0, task_errors: [],
})

const dateShortcuts = [
  { text: '今天', value: () => { const t = new Date(); return [t, t] } },
  { text: '最近7天', value: () => { const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 6); return [s, e] } },
  { text: '最近30天', value: () => { const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 29); return [s, e] } },
]

// 只展示有请求的模型，按错误数降序
const modelRows = computed(() =>
  (stats.by_model || []).filter(r => r.total_count > 0).sort((a, b) => b.error_count - a.error_count)
)
const taskErrors = computed(() => stats.task_errors || [])

function formatTime(iso) {
  if (!iso) return ''
  const d = parseServerDateTime(iso)
  if (!d) return ''
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function categoryClass(cat) {
  const map = {
    '认证错误': 'cat-auth', '额度不足': 'cat-quota', '请求限流': 'cat-rate',
    '请求超时': 'cat-timeout', '服务过载': 'cat-overload', '内容过滤': 'cat-filter',
    '模型未找到': 'cat-notfound', '上游异常': 'cat-upstream', '连接失败': 'cat-connect',
    '其他错误': 'cat-other',
  }
  return map[cat] || 'cat-other'
}

async function load() {
  loading.value = true
  try {
    const params = {}
    if (dateRange.value?.[0]) {
      params.start_date = dateRange.value[0].toISOString().slice(0, 10)
      params.end_date = dateRange.value[1].toISOString().slice(0, 10)
    }
    Object.assign(stats, await getErrorAnalysis(params))
  } finally { loading.value = false }
}
onMounted(load)
</script>

<style scoped>
/* ── ErrorAnalysis — Light Theme ── */

.dark-page { min-height: 100%; }
.header-actions { display: flex; align-items: center; gap: 10px; }

/* Healthy banner */
.healthy-banner {
  display: flex; align-items: center; gap: 16px;
  padding: 20px 24px; border-radius: 8px;
  background: rgba(5,150,105,0.05); border: 1px solid rgba(5,150,105,0.15);
  color: var(--color-success);
}
.healthy-text { display: flex; flex-direction: column; gap: 3px; }
.healthy-title { font-size: 15px; font-weight: 700; color: var(--color-success); }
.healthy-sub { font-size: 13px; color: var(--color-text-secondary); }

/* Metric cards */
.metric-card {
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 8px; padding: 18px;
}
.metric-icon-row { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
.metric-icon { width: 36px; height: 36px; border-radius: 8px; display: flex; align-items: center; justify-content: center; }
.metric-icon.rose { background: rgba(220,38,38,0.08); color: var(--color-danger); }
.metric-icon.muted { background: var(--color-bg-secondary); color: var(--color-text-muted); }
.metric-icon.cyan { background: rgba(124,58,237,0.08); color: var(--color-primary); }
.metric-icon.blue { background: rgba(59,130,246,0.08); color: #2563eb; }
.metric-icon.purple { background: rgba(124,58,237,0.08); color: var(--color-primary); }
.metric-label { font-size: 12px; font-weight: 500; color: var(--color-text-muted); letter-spacing: 0.02em; font-family: var(--font-mono); }
.metric-value { font-size: 26px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.1; }

.text-rose { color: var(--color-danger); }
.text-cyan { color: var(--color-primary); }
.text-blue { color: #2563eb; }
.text-muted { color: var(--color-text-muted); }

/* Tech card */
.tech-card { background: var(--color-bg-card); border: 1px solid var(--color-border); border-radius: 8px; }
.card-header {
  padding: 14px 20px; border-bottom: 1px solid var(--color-border-light);
  display: flex; align-items: center; justify-content: space-between;
}
.card-header h3 { font-size: 14px; font-weight: 700; color: var(--color-text-primary); }
.card-body { padding: 0; }
.card-body-pad { padding: 16px 20px; }

.cell-mono { font-family: var(--font-mono); font-size: 12px; color: var(--color-text-secondary); }

/* Category grid */
.category-grid { display: flex; flex-direction: column; gap: 12px; }
.category-item {
  display: grid; grid-template-columns: 1fr auto; grid-template-rows: auto auto;
  gap: 6px 12px; align-items: center;
}
.category-left { display: flex; align-items: center; }
.category-right { display: flex; align-items: center; gap: 8px; }
.category-count { font-size: 16px; font-weight: 700; color: var(--color-text-primary); }
.category-pct { font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono); }
.category-bar-track {
  grid-column: 1 / -1;
  height: 4px; border-radius: 2px; background: var(--color-border-light); overflow: hidden;
}
.category-bar-fill { height: 100%; border-radius: 2px; transition: width 0.3s ease; }
.category-bar-fill.cat-auth { background: #ea580c; }
.category-bar-fill.cat-quota { background: #dc2626; }
.category-bar-fill.cat-rate { background: #ca8a04; }
.category-bar-fill.cat-timeout { background: #7c3aed; }
.category-bar-fill.cat-overload { background: #dc2626; }
.category-bar-fill.cat-filter { background: #db2777; }
.category-bar-fill.cat-notfound { background: #64748b; }
.category-bar-fill.cat-upstream { background: #ea580c; }
.category-bar-fill.cat-connect { background: #ca8a04; }
.category-bar-fill.cat-other { background: #94a3b8; }

.model-error-reason { display: flex; align-items: center; gap: 6px; }
.empty-hint { font-size: 13px; color: var(--color-text-muted); padding: 16px 0; text-align: center; }

/* Error category tags — slightly darker for light bg readability */
.error-category-tag {
  display: inline-flex; align-items: center; flex-shrink: 0;
  padding: 2px 8px; border-radius: 4px;
  font-size: 11px; font-weight: 600; white-space: nowrap;
}
.error-category-tag.sm { padding: 1px 6px; font-size: 10px; }

.cat-auth { background: rgba(234,88,12,0.08); color: #ea580c; }
.cat-quota { background: rgba(220,38,38,0.08); color: #dc2626; }
.cat-rate { background: rgba(202,138,4,0.08); color: #a16207; }
.cat-timeout { background: rgba(124,58,237,0.08); color: #7c3aed; }
.cat-overload { background: rgba(220,38,38,0.08); color: #dc2626; }
.cat-filter { background: rgba(219,39,119,0.08); color: #db2777; }
.cat-notfound { background: rgba(100,116,139,0.08); color: #64748b; }
.cat-upstream { background: rgba(234,88,12,0.08); color: #ea580c; }
.cat-connect { background: rgba(202,138,4,0.08); color: #a16207; }
.cat-other { background: rgba(148,163,184,0.08); color: #64748b; }

.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.right { text-align: right; }

@media (max-width: 768px) {
  .grid-3 { grid-template-columns: 1fr; }
}
</style>
