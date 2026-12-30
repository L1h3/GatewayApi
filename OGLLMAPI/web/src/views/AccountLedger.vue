<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">财务流水</h2>
        <p class="page-desc">聚合充值入账、用量扣费、退款返还、补偿与调账，统一查看整个平台资金变动</p>
      </div>
      <div class="header-actions">
        <button class="export-btn" type="button" @click="handleExport">导出 CSV</button>
      </div>
    </div>

    <div class="content-card" style="margin-bottom: 20px">
      <div class="card-body-pad">
        <div class="filters">
          <div class="filter-row filter-row-main">
            <el-input
              v-model="filters.q"
              placeholder="搜索流水ID、用户、组织、订单号、request_id"
              clearable
              class="filter-item keyword"
              @keyup.enter="handleSearch"
            />
            <DarkSelect
              v-model="filters.entry_type"
              :options="entryTypeOptions"
              placeholder="流水类型"
              clearable
              class="filter-item"
            />
            <DarkSelect
              v-model="filters.direction"
              :options="directionOptions"
              placeholder="收支方向"
              clearable
              class="filter-item"
            />
            <DarkSelect
              v-model="filters.object_type"
              :options="objectTypeOptions"
              placeholder="对象类型"
              clearable
              class="filter-item"
            />
            <DarkSelect
              v-model="filters.operator"
              :options="operatorOptions"
              placeholder="操作人"
              clearable
              class="filter-item"
            />
          </div>
          <div class="filter-row filter-row-date">
            <el-date-picker
              v-model="dateRange"
              type="daterange"
              unlink-panels
              start-placeholder="开始日期"
              end-placeholder="结束日期"
              value-format="YYYY-MM-DD"
              class="filter-item date-range"
            />
            <div class="filter-actions">
              <button class="filter-btn primary" @click="handleSearch">查询</button>
              <button class="filter-btn" @click="resetFilters">重置</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="grid-4" style="margin-bottom:20px">
      <div class="metric-card">
        <div class="metric-label">流水总数</div>
        <div class="metric-value">{{ total }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">收入合计</div>
        <div class="metric-value income">¥{{ Number(summary.total_in || 0).toFixed(2) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">支出合计</div>
        <div class="metric-value expense">¥{{ Number(summary.total_out || 0).toFixed(2) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">净额</div>
        <div class="metric-value" :class="Number(summary.net_amount || 0) >= 0 ? 'income' : 'expense'">
          ¥{{ Number(summary.net_amount || 0).toFixed(2) }}
        </div>
      </div>
    </div>

    <div class="content-card" style="margin-bottom: 20px">
      <div class="card-body-pad">
        <div class="summary-head">
          <div>
            <div class="summary-title">分类汇总</div>
            <div class="summary-sub">汇总展示当前筛选条件下各类财务流水的笔数与金额</div>
          </div>
          <button class="chip-help-btn summary-help-btn" type="button" @click="toggleSummaryHelp">
            {{ summaryHelpExpanded ? '收起分类说明' : '分类说明' }}
          </button>
        </div>
        <div class="summary-chips">
          <div v-for="item in summary.type_summary || []" :key="item.entry_type" class="summary-chip">
            <span class="chip-name">{{ item.entry_type_label }}</span>
            <span class="chip-count">{{ item.count }} 笔</span>
            <span class="chip-amount">¥{{ Number(item.amount || 0).toFixed(2) }}</span>
          </div>
          <div v-if="!(summary.type_summary || []).length" class="empty-inline">当前筛选下暂无类型汇总</div>
        </div>
        <div v-if="summaryHelpExpanded" class="summary-help-panel">
          <div v-for="item in entryTypeDescriptionList" :key="item.value" class="summary-help-item">
            <div class="summary-help-label">{{ item.label }}</div>
            <div class="summary-help-text">{{ item.description }}</div>
          </div>
        </div>
      </div>
    </div>

    <div class="content-card">
      <div class="card-header">
        <div>
          <h3>流水明细</h3>
          <div class="card-sub">当前按时间倒序展示平台账务变化</div>
        </div>
      </div>
      <div class="card-body">
        <TableSkeleton v-if="loading" :rows="6" :columns="[1.4, 1, 1.7, 1.7, 1, 1.2, 0.8]" />
        <table v-else class="data-table">
          <thead>
            <tr>
              <th>类型</th>
              <th class="right">金额</th>
              <th>用户 / 组织</th>
              <th>关联信息</th>
              <th>操作人</th>
              <th>时间</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="row.id" class="data-row">
              <td>
                <div class="row-primary">{{ row.entry_type_label }}</div>
                <div class="row-secondary">{{ sourceTypeText(row.source_type) }}</div>
              </td>
              <td class="right cell-mono">
                <span :class="row.direction === 'in' ? 'amount-in' : 'amount-out'">
                  {{ row.direction === 'in' ? '+' : '-' }}¥{{ Number(row.amount || 0).toFixed(4) }}
                </span>
              </td>
              <td>
                <div class="row-primary">{{ row.username || '-' }}</div>
                <div class="row-secondary">{{ row.org_name || '个人账户' }}</div>
              </td>
              <td>
                <div class="ref-list">
                  <div v-if="row.order_no" class="ref-item">订单 {{ row.order_no }}</div>
                  <div v-if="row.request_id" class="ref-item mono">请求 {{ row.request_id }}</div>
                  <div v-if="!row.order_no && !row.request_id" class="ref-item mono">{{ row.reference_no || row.id }}</div>
                  <div v-if="row.remark" class="ref-sub">{{ row.remark }}</div>
                </div>
              </td>
              <td>
                <div class="row-primary">{{ row.operator || '-' }}</div>
                <div class="row-secondary">{{ statusText(row.status) }}</div>
              </td>
              <td class="cell-mono time-cell">{{ formatDateTime(row.created_at) }}</td>
              <td class="right">
                <button class="detail-btn" @click="openDetail(row)">详情</button>
              </td>
            </tr>
            <tr v-if="!rows.length">
              <td colspan="7" class="table-empty">暂无财务流水</td>
            </tr>
          </tbody>
        </table>

        <div v-if="totalPages > 1" class="page-nav">
          <el-pagination
            v-model:current-page="page"
            :page-size="pageSize"
            :total="total"
            :pager-count="7"
            layout="total, prev, pager, next"
            small
            @current-change="changePage"
          />
        </div>
      </div>
    </div>

    <el-dialog v-model="detailVisible" title="财务流水详情" width="760px" destroy-on-close>
      <div v-if="detail" class="detail-grid">
        <div class="detail-item">
          <div class="detail-label">流水ID</div>
          <div class="detail-value mono">{{ detail.id }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">流水类型</div>
          <div class="detail-value">{{ detail.entry_type_label }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">收支方向</div>
          <div class="detail-value">{{ detail.direction === 'in' ? '收入' : '支出' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">金额</div>
          <div class="detail-value mono">¥{{ Number(detail.amount || 0).toFixed(4) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">用户</div>
          <div class="detail-value">{{ detail.username || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">组织</div>
          <div class="detail-value">{{ detail.org_name || '个人账户' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">订单号</div>
          <div class="detail-value mono">{{ detail.order_no || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">请求ID</div>
          <div class="detail-value mono">{{ detail.request_id || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">关联编号</div>
          <div class="detail-value mono">{{ detail.reference_no || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">来源类型</div>
          <div class="detail-value">{{ sourceTypeText(detail.source_type) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付方式</div>
          <div class="detail-value">{{ paymentMethodText(detail.payment_method) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">状态</div>
          <div class="detail-value">{{ statusText(detail.status) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">第三方流水号</div>
          <div class="detail-value mono">{{ detail.trade_no || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">操作人</div>
          <div class="detail-value">{{ detail.operator || '-' }}</div>
        </div>
        <div class="detail-item detail-item-full">
          <div class="detail-label">备注</div>
          <div class="detail-value">{{ detail.remark || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">创建时间</div>
          <div class="detail-value mono">{{ formatDateTime(detail.created_at) }}</div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import DarkSelect from '../components/DarkSelect.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { exportAccountLedger, getAccountLedger } from '../api'
import { formatServerDateTime } from '../utils/datetime'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const dateRange = ref([])
const detailVisible = ref(false)
const detail = ref(null)
const operators = ref([])
const summaryHelpExpanded = ref(false)
const summary = ref({
  total_in: 0,
  total_out: 0,
  net_amount: 0,
  type_summary: [],
})

const entryTypeDescriptionList = [
  { value: 'payment', label: '在线支付到账', description: '用户完成支付宝、微信等在线支付后，平台收到支付渠道回款形成的入账流水，通常对应外部支付订单。' },
  { value: 'recharge', label: '后台充值', description: '由平台管理员在后台直接为用户或组织增加余额形成的流水，不经过外部支付渠道。' },
  { value: 'usage_charge', label: '用量扣费', description: '模型调用或相关资源消耗完成结算后，从余额中扣减的流水，反映真实用量成本。' },
  { value: 'refund', label: '退款返还', description: '已支付订单发生退款后，原先扣除或支付的金额按规则返还形成的回退流水。' },
  { value: 'compensation', label: '补偿入账', description: '用于平台补偿、活动赠送、客服补发等增加余额场景，财务流水中会显示为补偿入账。' },
  { value: 'adjustment', label: '手工调账', description: '用于人工修正余额，可增加或扣减，适合处理账务纠偏、异常修正等场景。' },
]

const filters = ref({
  q: '',
  entry_type: '',
  direction: '',
  object_type: '',
  operator: '',
})

const entryTypeOptions = [
  { value: '', label: '全部类型' },
  ...entryTypeDescriptionList.map(item => ({ value: item.value, label: item.label })),
]

const directionOptions = [
  { value: '', label: '全部方向' },
  { value: 'in', label: '收入' },
  { value: 'out', label: '支出' },
]

const objectTypeOptions = [
  { value: '', label: '全部对象' },
  { value: 'user', label: '用户' },
  { value: 'org', label: '组织' },
]

const operatorOptions = computed(() => [
  { value: '', label: '全部操作人' },
  ...operators.value.map(name => ({ value: name, label: name })),
])

const totalPages = computed(() => Math.ceil(total.value / pageSize.value) || 1)

function buildParams() {
  return {
    page: page.value,
    page_size: pageSize.value,
    q: (filters.value.q || '').trim() || undefined,
    entry_type: filters.value.entry_type || undefined,
    direction: filters.value.direction || undefined,
    object_type: filters.value.object_type || undefined,
    operator: filters.value.operator || undefined,
    start_date: dateRange.value?.[0] || undefined,
    end_date: dateRange.value?.[1] || undefined,
  }
}

function formatDateTime(value) {
  return formatServerDateTime(value)
}

function paymentMethodText(method) {
  return {
    alipay: '支付宝',
    wechat: '微信',
    mock: '模拟充值',
  }[method] || (method || '-')
}

function statusText(status) {
  return {
    paid: '已支付',
    pending: '待支付',
    failed: '失败',
    refunded: '已退款',
    applied: '已生效',
  }[status] || (status || '-')
}

function sourceTypeText(sourceType) {
  return {
    payment: '在线支付',
    manual: '手工操作',
    gift: '赠送',
    pre_consume: '预扣阶段',
    settle_charge: '结算阶段',
    settle_refund: '结算退款',
    refund: '退款',
  }[sourceType] || (sourceType || '-')
}

async function load() {
  loading.value = true
  try {
    const res = await getAccountLedger(buildParams())
    rows.value = res.items || []
    total.value = Number(res.total || 0)
    summary.value = res.summary || { total_in: 0, total_out: 0, net_amount: 0, type_summary: [] }
    operators.value = res.operators || []
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  load()
}

function resetFilters() {
  filters.value = {
    q: '',
    entry_type: '',
    direction: '',
    object_type: '',
    operator: '',
  }
  dateRange.value = []
  page.value = 1
  load()
}

function changePage(nextPage) {
  page.value = nextPage
  load()
}

function openDetail(row) {
  detail.value = row
  detailVisible.value = true
}

function handleExport() {
  exportAccountLedger(buildParams())
}

function toggleSummaryHelp() {
  summaryHelpExpanded.value = !summaryHelpExpanded.value
}

onMounted(load)
</script>

<style scoped>
.header-actions {
  display: flex;
  gap: 10px;
}
.export-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 92px;
  height: 36px;
  padding: 0 16px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
  transition: background 160ms ease, border-color 160ms ease, color 160ms ease;
}
.export-btn:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
  background: rgba(123, 92, 255, 0.04);
}
.filters {
  --ledger-filter-height: 36px;
  --ledger-keyword-column: minmax(300px, 1.45fr);
  --ledger-filter-column: minmax(140px, 0.75fr);
  display: grid;
  grid-template-columns: var(--ledger-keyword-column) repeat(4, var(--ledger-filter-column));
  column-gap: 10px;
  row-gap: 12px;
}
.filter-row {
  display: contents;
}
.filter-actions {
  display: grid;
  grid-template-columns: repeat(2, 74px);
  gap: 10px;
  align-items: center;
  justify-self: start;
}
.filter-item {
  width: 100%;
  min-width: 0;
}
.filter-item.keyword {
  width: 100%;
}
.filter-item.date-range {
  width: 100%;
}
.filter-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 74px;
  height: var(--ledger-filter-height);
  padding: 0 12px;
  border-radius: 7px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  cursor: pointer;
  transition: background 160ms ease, border-color 160ms ease, color 160ms ease;
}
.filter-btn:hover {
  border-color: var(--color-border-hover);
  color: var(--color-text-primary);
}
.filter-btn.primary {
  border-color: var(--color-primary);
  background: var(--color-primary);
  color: #fff;
}
.filter-btn.primary:hover {
  border-color: var(--color-primary);
  background: #6d28d9;
  color: #fff;
}
.filters :deep(.ds-trigger),
.filters :deep(.el-input__wrapper),
.filters :deep(.el-date-editor.el-input__wrapper) {
  height: var(--ledger-filter-height);
  min-height: var(--ledger-filter-height);
  border-radius: 7px;
  box-sizing: border-box;
}
.filters :deep(.ds-trigger) {
  padding: 0 12px;
  border-color: var(--color-border);
}
.filters :deep(.ds-trigger:hover) {
  border-color: var(--color-border-hover);
}
.filters :deep(.ds-selected-text),
.filters :deep(.ds-placeholder),
.filters :deep(.el-input__inner),
.filters :deep(.el-range-input) {
  font-size: 12.5px;
}
.filters :deep(.el-input__wrapper),
.filters :deep(.el-date-editor.el-input__wrapper) {
  padding: 0 12px;
  background: #fff;
  box-shadow: 0 0 0 1px var(--color-border) inset;
}
.filters :deep(.el-input__wrapper:hover),
.filters :deep(.el-date-editor.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--color-border-hover) inset;
}
.filters :deep(.el-input__wrapper.is-focus),
.filters :deep(.el-date-editor.el-input__wrapper.is-active),
.filters :deep(.el-date-editor.el-input__wrapper:focus-within) {
  box-shadow: 0 0 0 1px var(--color-primary) inset;
}
.filters :deep(.el-input__inner) {
  height: calc(var(--ledger-filter-height) - 2px);
  line-height: calc(var(--ledger-filter-height) - 2px);
}
.filters :deep(.el-date-editor.el-input__wrapper) {
  width: 100%;
  padding-left: 11px;
  padding-right: 10px;
}
.filters :deep(.el-range-input) {
  color: var(--color-text-primary);
}
.filters :deep(.el-range-separator) {
  flex: 0 0 22px;
  height: calc(var(--ledger-filter-height) - 2px);
  padding: 0;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: calc(var(--ledger-filter-height) - 2px);
}
.filters :deep(.el-range__icon),
.filters :deep(.el-range__close-icon) {
  font-size: 13px;
  line-height: calc(var(--ledger-filter-height) - 2px);
}
.metric-value.income,
.amount-in {
  color: var(--color-success);
}
.metric-value.expense,
.amount-out {
  color: var(--color-danger);
}
.summary-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.summary-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.summary-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.summary-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--color-text-muted);
}
.summary-chip {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-height: 36px;
  padding: 0 12px;
  border-radius: 10px;
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border);
}
.chip-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.chip-help-btn {
  height: 24px;
  padding: 0 8px;
  border: 1px solid rgba(123, 92, 255, 0.18);
  border-radius: 999px;
  background: rgba(123, 92, 255, 0.08);
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
}
.chip-help-btn:hover {
  border-color: rgba(123, 92, 255, 0.3);
  background: rgba(123, 92, 255, 0.14);
}
.summary-help-btn {
  flex-shrink: 0;
  margin-left: auto;
}
.chip-count,
.chip-amount {
  font-size: 12px;
  color: var(--color-text-muted);
}
.summary-help-panel {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.summary-help-item {
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--color-border);
  background: var(--color-bg-secondary);
}
.summary-help-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.summary-help-text {
  margin-top: 6px;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.6;
}
.empty-inline {
  font-size: 12px;
  color: var(--color-text-muted);
}
.row-primary {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.row-secondary,
.ref-sub {
  margin-top: 3px;
  font-size: 11px;
  color: var(--color-text-muted);
}
.ref-list {
  min-width: 0;
}
.ref-item {
  font-size: 12px;
  color: var(--color-text-primary);
}
.ref-item.mono,
.cell-mono,
.time-cell,
.mono {
  font-family: var(--font-mono);
}
.time-cell {
  font-size: 11px;
}
.detail-btn {
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.detail-btn:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 18px;
}
.detail-item {
  min-width: 0;
}
.detail-item-full {
  grid-column: 1 / -1;
}
.detail-label {
  font-size: 12px;
  color: var(--color-text-muted);
  margin-bottom: 6px;
}
.detail-value {
  font-size: 13px;
  color: var(--color-text-primary);
  word-break: break-all;
}
.page-nav {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-top: 2px;
  padding: 14px 16px 16px;
  border-top: 1px solid var(--color-border-light);
  background: linear-gradient(180deg, rgba(123, 92, 255, 0.03) 0%, rgba(123, 92, 255, 0) 100%);
}
@media (max-width: 900px) {
  .filters {
    grid-template-columns: 1fr;
  }
  .filter-item,
  .filter-item.keyword,
  .filter-item.date-range {
    width: 100%;
    max-width: none;
  }
  .filter-btn {
    width: 100%;
  }
  .filter-actions {
    width: 100%;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .summary-head {
    flex-direction: column;
    align-items: stretch;
  }
  .summary-help-btn {
    margin-left: 0;
  }
  .summary-help-panel {
    grid-template-columns: 1fr;
  }
  .detail-grid {
    grid-template-columns: 1fr;
  }
  .detail-item-full {
    grid-column: auto;
  }
  .page-nav {
    justify-content: center;
    padding-left: 12px;
    padding-right: 12px;
  }
}
</style>
