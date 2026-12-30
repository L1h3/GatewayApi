<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">充值台账</h2>
        <p class="page-desc">查看平台全部充值类记录，覆盖在线支付到账、手工充值和体验金等入账记录</p>
      </div>
    </div>

    <div class="content-card" style="margin-bottom: 20px">
      <div class="card-body-pad">
        <div class="filters">
          <el-input
            v-model="filters.q"
            placeholder="搜索记录ID、用户、组织、订单号、备注"
            clearable
            class="filter-item keyword"
            @keyup.enter="handleSearch"
          />
          <DarkSelect
            v-model="filters.record_type"
            :options="typeOptions"
            placeholder="记录类型"
            clearable
            class="filter-item"
          />
          <DarkSelect
            v-model="filters.object_type"
            :options="objectOptions"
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
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            unlink-panels
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            class="filter-item date-range"
          />
          <button class="filter-btn primary" @click="handleSearch">查询</button>
          <button class="filter-btn" @click="resetFilters">重置</button>
          <button class="filter-btn" @click="handleExport">导出</button>
        </div>
      </div>
    </div>

    <div class="grid-4" style="margin-bottom:20px">
      <div class="metric-card">
        <div class="metric-label">记录总数</div>
        <div class="metric-value">{{ total }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">充值总额</div>
        <div class="metric-value">¥{{ summary.totalAmount.toFixed(2) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">在线支付到账</div>
        <div class="metric-value">¥{{ summary.paymentAmount.toFixed(2) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">手工 / 赠送类</div>
        <div class="metric-value">¥{{ summary.manualAmount.toFixed(2) }}</div>
      </div>
    </div>

    <div class="content-card" style="margin-bottom:20px">
      <div class="card-header">
        <div>
          <h3>类型分布</h3>
          <div class="card-sub">按当前筛选条件统计</div>
        </div>
      </div>
      <div class="card-body">
        <div class="type-grid">
          <div v-for="item in typeSummary" :key="item.type + item.type_label" class="type-chip">
            <div class="type-chip-title">{{ item.type_label }}</div>
            <div class="type-chip-meta">{{ item.count }} 条 · ¥{{ Number(item.amount || 0).toFixed(2) }}</div>
          </div>
          <div v-if="!typeSummary.length" class="table-empty">暂无统计数据</div>
        </div>
      </div>
    </div>

    <div class="content-card">
      <div class="card-header">
        <div>
          <h3>充值记录</h3>
          <div class="card-sub">按充值类资金入账视角查看平台流水</div>
        </div>
      </div>
      <div class="card-body">
        <TableSkeleton v-if="loading" :rows="6" :columns="[1.4, 1, 1, 1.2, 1, 1.2, 1.2, 1]" />
        <div v-else class="ledger-table-wrap">
          <table class="data-table recharge-table">
            <colgroup>
              <col class="col-record">
              <col class="col-type">
              <col class="col-amount">
              <col class="col-target">
              <col class="col-operator">
              <col class="col-order">
              <col class="col-time">
              <col class="col-action">
            </colgroup>
            <thead>
              <tr>
                <th>记录</th>
                <th>类型</th>
                <th class="right">金额</th>
                <th>入账对象</th>
                <th>操作人</th>
                <th>关联订单</th>
                <th>创建时间</th>
                <th class="right sticky-action-col">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in rows" :key="row.id" class="data-row">
                <td>
                  <div class="record-cell">
                    <span class="record-id" :title="row.id">#{{ shortRecordId(row.id) }}</span>
                    <span v-if="row.remark" class="record-remark" :title="row.remark">{{ row.remark }}</span>
                  </div>
                </td>
                <td>
                  <span class="status-pill" :class="typeClass(row)">{{ row.type_label }}</span>
                </td>
                <td class="right cell-mono">¥{{ Number(row.amount || 0).toFixed(2) }}</td>
                <td>
                  <div class="target-cell">
                    <span class="target-kind">{{ row.object_type === 'org' ? '组织' : '用户' }}</span>
                    <span class="target-name" :title="targetName(row)">{{ targetName(row) }}</span>
                  </div>
                </td>
                <td>
                  <span class="cell-text" :title="row.operator || '-'">{{ row.operator || '-' }}</span>
                </td>
                <td>
                  <div class="order-cell">
                    <span class="order-no" :title="row.order_no || '-'">{{ shortOrderNo(row.order_no) }}</span>
                    <span v-if="row.payment_status" class="row-secondary">支付状态 {{ paymentStatusText(row.payment_status) }}</span>
                  </div>
                </td>
                <td class="cell-mono time-cell">{{ formatDateTime(row.created_at) }}</td>
                <td class="right sticky-action-col">
                  <button class="detail-btn" @click="openDetail(row.id)">详情</button>
                </td>
              </tr>
              <tr v-if="!rows.length">
                <td colspan="8" class="table-empty">暂无充值记录</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="totalPages > 1" class="page-nav">
          <button class="page-btn" :disabled="page <= 1" @click="changePage(page - 1)">&lt;</button>
          <span class="page-info">{{ page }} / {{ totalPages }}</span>
          <button class="page-btn" :disabled="page >= totalPages" @click="changePage(page + 1)">&gt;</button>
        </div>
      </div>
    </div>

    <el-dialog v-model="detailVisible" title="充值记录详情" width="760px" destroy-on-close>
      <div v-if="detailLoading" class="detail-loading">正在加载充值记录详情...</div>
      <div v-else-if="detail" class="detail-grid">
        <div class="detail-item">
          <div class="detail-label">记录ID</div>
          <div class="detail-value mono">{{ detail.id }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">类型</div>
          <div class="detail-value">
            <span class="status-pill" :class="typeClass(detail)">{{ detail.type_label }}</span>
          </div>
        </div>
        <div class="detail-item">
          <div class="detail-label">金额</div>
          <div class="detail-value mono">¥{{ Number(detail.amount || 0).toFixed(2) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">对象类型</div>
          <div class="detail-value">{{ detail.object_type === 'org' ? '组织' : '用户' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">用户</div>
          <div class="detail-value">{{ detail.username || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">用户邮箱</div>
          <div class="detail-value">{{ detail.user_email || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">组织</div>
          <div class="detail-value">{{ detail.org_name || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">操作人</div>
          <div class="detail-value">{{ detail.operator || '-' }}</div>
        </div>
        <div class="detail-item detail-item-span-2">
          <div class="detail-label">备注</div>
          <div class="detail-value detail-remark">{{ detail.remark || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">关联订单号</div>
          <div class="detail-value mono">{{ detail.order_no || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付状态</div>
          <div class="detail-value">{{ paymentStatusText(detail.payment_status) || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付方式</div>
          <div class="detail-value">{{ paymentMethodText(detail.payment_method) || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">第三方流水号</div>
          <div class="detail-value mono">{{ detail.trade_no || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付时间</div>
          <div class="detail-value mono">{{ formatDateTime(detail.paid_at) || '-' }}</div>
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
import { exportRechargeRecords, getRechargeRecordDetail, getRechargeRecords } from '../api'
import DarkSelect from '../components/DarkSelect.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const dateRange = ref([])
const typeSummary = ref([])
const operators = ref([])
const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref(null)

const filters = ref({
  q: '',
  record_type: '',
  object_type: '',
  operator: '',
})

const typeOptions = [
  { value: '', label: '全部类型' },
  { value: 'payment', label: '在线支付到账' },
  { value: 'manual', label: '手工 / 赠送类' },
]

const objectOptions = [
  { value: '', label: '全部对象' },
  { value: 'user', label: '用户' },
  { value: 'org', label: '组织' },
]

const operatorOptions = computed(() => [
  { value: '', label: '全部操作人' },
  ...operators.value.map(item => ({ value: item, label: item })),
])

const totalPages = computed(() => Math.ceil(total.value / pageSize.value) || 1)
const summary = computed(() => {
  const totalAmount = Number(
    typeSummary.value.reduce((sum, item) => sum + Number(item.amount || 0), 0)
  )
  const paymentAmount = Number(
    typeSummary.value
      .filter(item => item.type === 'payment')
      .reduce((sum, item) => sum + Number(item.amount || 0), 0)
  )
  return {
    totalAmount,
    paymentAmount,
    manualAmount: totalAmount - paymentAmount,
  }
})

function buildParams() {
  return {
    page: page.value,
    page_size: pageSize.value,
    q: (filters.value.q || '').trim() || undefined,
    record_type: filters.value.record_type || undefined,
    object_type: filters.value.object_type || undefined,
    operator: filters.value.operator || undefined,
    start_date: dateRange.value?.[0] || undefined,
    end_date: dateRange.value?.[1] || undefined,
  }
}

function formatDateTime(value) {
  return formatServerDateTime(value)
}

function shortRecordId(value) {
  const text = String(value || '').trim()
  if (!text) return '-'
  return text.length > 8 ? text.slice(0, 8) : text
}

function shortOrderNo(value) {
  const text = String(value || '').trim()
  if (!text) return '-'
  return text.length > 18 ? `${text.slice(0, 10)}...${text.slice(-4)}` : text
}

function targetName(row) {
  if (row?.object_type === 'org') return row.org_name || '-'
  return row?.username || '-'
}

function paymentStatusText(value) {
  return {
    pending: '待支付',
    paid: '已支付',
    failed: '失败',
    refunded: '已退款',
  }[value] || value || ''
}

function paymentMethodText(value) {
  return {
    alipay: '支付宝',
    wechat: '微信',
    mock: '模拟充值',
  }[value] || value || ''
}

function typeClass(row) {
  if (row?.type === 'payment') return 'paid'
  if ((row?.operator || '').toLowerCase() === '[dev]mock') return 'pending'
  return 'manual'
}

async function load() {
  loading.value = true
  try {
    const res = await getRechargeRecords(buildParams())
    rows.value = res.items || []
    total.value = Number(res.total || 0)
    typeSummary.value = res.summary?.type_summary || []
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
    record_type: '',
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

function handleExport() {
  exportRechargeRecords(buildParams())
}

async function openDetail(recordId) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await getRechargeRecordDetail(recordId)
  } finally {
    detailLoading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.filter-item {
  width: 160px;
}
.filter-item.keyword {
  width: 320px;
}
.filter-item.date-range {
  width: 300px;
}
.filter-btn {
  height: 34px;
  padding: 0 14px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
}
.filter-btn.primary {
  color: #fff;
  border-color: var(--color-primary);
  background: var(--color-primary);
}
.grid-4 {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}
.metric-card {
  border: 1px solid var(--color-border);
  border-radius: 12px;
  background: var(--color-bg-elevated);
  padding: 18px;
}
.metric-label {
  color: var(--color-text-muted);
  font-size: 12px;
}
.metric-value {
  margin-top: 8px;
  font-size: 26px;
  line-height: 1;
  font-weight: 700;
  color: var(--color-text-primary);
  font-family: var(--font-mono);
}
.type-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
}
.type-chip {
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: var(--color-bg-elevated);
  padding: 14px 16px;
}
.type-chip-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.type-chip-meta {
  margin-top: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-family: var(--font-mono);
}
.ledger-table-wrap {
  width: 100%;
  overflow-x: auto;
  overflow-y: visible;
  -webkit-overflow-scrolling: touch;
}
.recharge-table {
  min-width: 1080px;
  table-layout: fixed;
}
.recharge-table .col-record { width: 220px; }
.recharge-table .col-type { width: 132px; }
.recharge-table .col-amount { width: 112px; }
.recharge-table .col-target { width: 190px; }
.recharge-table .col-operator { width: 136px; }
.recharge-table .col-order { width: 170px; }
.recharge-table .col-time { width: 156px; }
.recharge-table .col-action { width: 96px; }
.recharge-table th,
.recharge-table td {
  overflow: hidden;
}
.record-cell,
.target-cell,
.order-cell {
  min-width: 0;
}
.record-cell {
  display: grid;
  gap: 4px;
}
.record-id {
  display: inline-flex;
  width: fit-content;
  max-width: 100%;
  padding: 2px 7px;
  border-radius: 7px;
  background: var(--color-bg-hover);
  border: 1px solid var(--color-border-light);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
}
.record-remark {
  min-width: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.35;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.row-secondary {
  margin-top: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.target-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}
.target-kind {
  flex: 0 0 auto;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--color-primary-bg);
  color: var(--color-primary-dark);
  font-size: 12px;
  font-weight: 600;
}
.target-name,
.cell-text,
.order-no {
  min-width: 0;
  display: block;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.target-name {
  color: var(--color-text-primary);
  font-weight: 500;
}
.order-no {
  color: var(--color-text-primary);
}
.sticky-action-col {
  position: sticky;
  right: 0;
  z-index: 2;
  background: var(--color-bg-card);
  box-shadow: -12px 0 18px -18px rgba(15, 23, 42, 0.42);
}
th.sticky-action-col {
  z-index: 3;
  background: var(--color-bg-hover);
}
.data-row:hover .sticky-action-col {
  background: var(--color-bg-hover);
}
.mono, .cell-mono, .time-cell {
  font-family: var(--font-mono);
}
.time-cell {
  white-space: normal;
  line-height: 1.35;
}
.status-pill.manual {
  background: rgba(59, 130, 246, 0.14);
  color: #60a5fa;
}
.page-nav {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 10px;
  padding-top: 16px;
}
.page-btn, .detail-btn {
  min-width: 68px;
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
  white-space: nowrap;
}
.page-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.page-info {
  font-family: var(--font-mono);
  color: var(--color-text-muted);
}
.table-empty {
  text-align: center;
  color: var(--color-text-muted);
  padding: 28px 0;
}
.detail-loading {
  color: var(--color-text-muted);
}
.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 18px;
}
.detail-item {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border);
}
.detail-item-span-2 {
  grid-column: 1 / -1;
}
.detail-label {
  color: var(--color-text-muted);
  font-size: 12px;
}
.detail-value {
  margin-top: 6px;
  color: var(--color-text-primary);
  word-break: break-word;
}
.detail-remark {
  white-space: pre-wrap;
}
@media (max-width: 1200px) {
  .grid-4 {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 768px) {
  .filters {
    align-items: stretch;
  }
  .filter-item,
  .filter-item.keyword,
  .filter-item.date-range {
    width: 100%;
  }
  .grid-4,
  .detail-grid {
    grid-template-columns: 1fr;
  }
  .detail-item-span-2 {
    grid-column: auto;
  }
}
</style>
