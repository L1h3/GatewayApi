<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">支付管理</h2>
        <p class="page-desc">查看平台全部支付订单，支持筛选、搜索和详情查看</p>
      </div>
      <div class="header-actions">
        <button class="export-btn" type="button" @click="handleExport">导出 CSV</button>
      </div>
    </div>

    <div class="content-card" style="margin-bottom: 20px">
      <div class="card-body-pad">
        <div class="filters">
          <el-input
            v-model="filters.q"
            placeholder="搜索订单号、用户名、组织名"
            clearable
            class="filter-item keyword"
            @keyup.enter="handleSearch"
          />
          <DarkSelect
            v-model="filters.status"
            :options="statusOptions"
            placeholder="订单状态"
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
          <div class="filter-actions">
            <button class="filter-btn primary" @click="handleSearch">查询</button>
            <button class="filter-btn" @click="resetFilters">重置</button>
          </div>
        </div>
      </div>
    </div>

    <div class="grid-4" style="margin-bottom:20px">
      <div class="metric-card">
        <div class="metric-label">订单总数</div>
        <div class="metric-value">{{ summary.total }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">已支付金额</div>
        <div class="metric-value">¥{{ summary.paidAmount.toFixed(2) }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">待支付订单</div>
        <div class="metric-value">{{ summary.pending }}</div>
      </div>
      <div class="metric-card">
        <div class="metric-label">已退款订单</div>
        <div class="metric-value">{{ summary.refunded }}</div>
      </div>
    </div>

    <div class="content-card">
      <div class="card-header">
        <div>
          <h3>支付订单</h3>
          <div class="card-sub">按平台维度查看全部支付记录</div>
        </div>
      </div>
      <div class="card-body">
        <TableSkeleton v-if="loading" :rows="6" :columns="[1.4, 1.2, 1, 1, 1, 1, 1.2, 1.2, 1]" />
        <table v-else class="data-table">
          <thead>
            <tr>
              <th>订单号</th>
              <th>用户</th>
              <th>组织</th>
              <th class="right">金额</th>
              <th>支付方式</th>
              <th>状态</th>
              <th>创建时间</th>
              <th>支付时间</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="row.id" class="data-row">
              <td>
                <div class="row-primary">{{ row.order_no }}</div>
              </td>
              <td>
                <div class="row-primary">{{ row.username || '-' }}</div>
              </td>
              <td>
                <div class="row-primary">{{ row.org_name || '-' }}</div>
              </td>
              <td class="right cell-mono">¥{{ Number(row.amount || 0).toFixed(2) }}</td>
              <td>{{ methodText(row.payment_method) }}</td>
              <td>
                <span class="status-pill" :class="row.status">{{ statusText(row.status) }}</span>
              </td>
              <td class="cell-mono time-cell">{{ formatDateTime(row.created_at) }}</td>
              <td class="cell-mono time-cell">{{ formatDateTime(row.paid_at) || '-' }}</td>
              <td class="right">
                <div class="row-actions">
                  <button class="detail-btn" @click="openDetail(row.id)">详情</button>
                </div>
              </td>
            </tr>
            <tr v-if="!rows.length">
              <td colspan="9" class="table-empty">暂无支付订单</td>
            </tr>
          </tbody>
        </table>

        <div v-if="totalPages > 1" class="page-nav">
          <button class="page-btn" :disabled="page <= 1" @click="changePage(page - 1)">&lt;</button>
          <span class="page-info">{{ page }} / {{ totalPages }}</span>
          <button class="page-btn" :disabled="page >= totalPages" @click="changePage(page + 1)">&gt;</button>
        </div>
      </div>
    </div>

    <el-dialog v-model="detailVisible" title="支付订单详情" width="760px" destroy-on-close>
      <div v-if="detailLoading" class="detail-loading">正在加载订单详情...</div>
      <div v-else-if="detail" class="detail-grid">
        <div class="detail-item">
          <div class="detail-label">订单号</div>
          <div class="detail-value mono">{{ detail.order_no }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付状态</div>
          <div class="detail-value">
            <span class="status-pill" :class="detail.status">{{ statusText(detail.status) }}</span>
          </div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付金额</div>
          <div class="detail-value mono">¥{{ Number(detail.amount || 0).toFixed(2) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付方式</div>
          <div class="detail-value">{{ methodText(detail.payment_method) }}</div>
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
          <div class="detail-label">第三方交易号</div>
          <div class="detail-value mono">{{ detail.trade_no || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">创建时间</div>
          <div class="detail-value mono">{{ formatDateTime(detail.created_at) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">支付时间</div>
          <div class="detail-value mono">{{ formatDateTime(detail.paid_at) || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">退款状态</div>
          <div class="detail-value">{{ refundStatusText(detail.refund_status) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">退款金额</div>
          <div class="detail-value mono">¥{{ Number(detail.refund_amount || 0).toFixed(2) }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">退款时间</div>
          <div class="detail-value mono">{{ formatDateTime(detail.refunded_at) || '-' }}</div>
        </div>
        <div class="detail-item">
          <div class="detail-label">退款单号</div>
          <div class="detail-value mono">{{ detail.refund_request_no || '-' }}</div>
        </div>
        <div class="detail-item detail-item-full">
          <div class="detail-label">退款说明</div>
          <div class="detail-value">{{ detail.refund_reason || '未发起退款' }}</div>
        </div>
        <div v-if="canRefund(detail)" class="detail-item detail-item-full refund-tip">
          当前订单支持支付宝原路全额退款。退款成功后，平台会同步扣回该笔充值已入账的余额；若当前余额不足，退款会失败。
        </div>
      </div>
      <template #footer>
        <button class="filter-btn" @click="detailVisible = false">关闭</button>
        <button
          v-if="detail && canRefund(detail)"
          class="filter-btn primary"
          :disabled="refundSubmitting"
          @click="openRefundDialog(detail)"
        >
          {{ refundSubmitting ? '处理中...' : '原路退款' }}
        </button>
      </template>
    </el-dialog>

    <el-dialog v-model="refundVisible" title="支付宝原路退款" width="560px" destroy-on-close>
      <div v-if="refundTarget" class="form-grid">
        <div class="form-meta">订单号：<span class="mono">{{ refundTarget.order_no }}</span></div>
        <div class="form-meta">退款金额：<span class="mono">¥{{ Number(refundTarget.amount || 0).toFixed(2) }}</span></div>
        <div class="form-meta">支付方式：<span>{{ methodText(refundTarget.payment_method) }}</span></div>
        <div class="refund-alert">
          本次只支持支付宝原路全额退款。退款成功后，会同步扣回平台内该笔充值已经入账的余额；如果当前余额不足，将无法退款。
        </div>
        <el-input
          v-model="refundReason"
          type="textarea"
          :rows="4"
          resize="none"
          placeholder="请输入退款原因"
        />
      </div>
      <template #footer>
        <button class="filter-btn" @click="refundVisible = false">取消</button>
        <button class="filter-btn primary" :disabled="refundSubmitting" @click="submitRefund">
          {{ refundSubmitting ? '提交中...' : '确认原路退款' }}
        </button>
      </template>
    </el-dialog>

  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { exportAdminPayments, getAdminPaymentDetail, getAdminPayments, refundAdminPayment } from '../api'
import DarkSelect from '../components/DarkSelect.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const dateRange = ref([])
const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref(null)
const refundVisible = ref(false)
const refundSubmitting = ref(false)
const refundTarget = ref(null)
const refundReason = ref('')

const filters = ref({
  q: '',
  status: '',
})

const statusOptions = [
  { value: '', label: '全部状态' },
  { value: 'pending', label: '待支付' },
  { value: 'paid', label: '已支付' },
  { value: 'failed', label: '失败' },
  { value: 'refunded', label: '已退款' },
]

const totalPages = computed(() => Math.ceil(total.value / pageSize.value) || 1)
const summary = computed(() => {
  const data = lastSummary.value
  return {
    total: Number(data.total || total.value || 0),
    pending: Number(data.pending || 0),
    refunded: Number(data.refunded || 0),
    paidAmount: Number(data.paid_amount || 0),
  }
})
const lastSummary = ref({ total: 0, paid_amount: 0, pending: 0, refunded: 0 })

function statusText(status) {
  return {
    pending: '待支付',
    paid: '已支付',
    failed: '失败',
    refunded: '已退款',
  }[status] || status || '-'
}

function refundStatusText(status) {
  return {
    none: '未退款',
    processing: '退款处理中',
    success: '退款成功',
    failed: '退款失败',
    unknown: '待确认',
  }[status] || status || '-'
}

function methodText(method) {
  return {
    alipay: '支付宝',
    wechat: '微信',
    mock: '模拟充值',
  }[method] || method || '-'
}

function formatDateTime(value) {
  return formatServerDateTime(value)
}

function buildParams() {
  return {
    page: page.value,
    page_size: pageSize.value,
    q: (filters.value.q || '').trim() || undefined,
    status: filters.value.status || undefined,
    start_date: dateRange.value?.[0] || undefined,
    end_date: dateRange.value?.[1] || undefined,
  }
}

async function load() {
  loading.value = true
  try {
    const res = await getAdminPayments(buildParams())
    rows.value = res.items || []
    total.value = Number(res.total || 0)
    lastSummary.value = res.summary || { total: 0, paid_amount: 0, pending: 0, refunded: 0 }
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  load()
}

function changePage(nextPage) {
  page.value = nextPage
  load()
}

function resetFilters() {
  filters.value = { q: '', status: '' }
  dateRange.value = []
  page.value = 1
  load()
}

function handleExport() {
  exportAdminPayments(buildParams())
}

async function openDetail(paymentId) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await getAdminPaymentDetail(paymentId)
  } finally {
    detailLoading.value = false
  }
}

function canRefund(row) {
  return (
    row &&
    row.payment_method === 'alipay' &&
    row.status === 'paid' &&
    !String(row.order_no || '').startsWith('SUB-') &&
    !['processing', 'success'].includes(String(row.refund_status || 'none'))
  )
}

function openRefundDialog(row) {
  refundTarget.value = row
  refundReason.value = ''
  refundVisible.value = true
}

async function submitRefund() {
  if (!refundTarget.value?.id) return
  const reason = refundReason.value.trim()
  if (!reason) return ElMessage.warning('请输入退款原因')
  refundSubmitting.value = true
  try {
    await refundAdminPayment(refundTarget.value.id, { reason })
    refundVisible.value = false
    await openDetail(refundTarget.value.id)
    await load()
    ElMessage.success('原路退款已完成')
  } catch (error) {
    ElMessage.error(error?.message || '原路退款失败')
  } finally {
    refundSubmitting.value = false
  }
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
  --payment-filter-height: 36px;
  --payment-keyword-column: minmax(300px, 380px);
  --payment-select-column: minmax(150px, 220px);
  display: grid;
  grid-template-columns: var(--payment-keyword-column) var(--payment-select-column) var(--payment-keyword-column) max-content;
  gap: 10px;
  align-items: center;
  justify-content: start;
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
.filter-actions {
  display: grid;
  grid-template-columns: repeat(2, 74px);
  gap: 10px;
  align-items: center;
}
.filter-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: var(--payment-filter-height);
  min-width: 74px;
  padding: 0 14px;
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
.filter-actions .filter-btn {
  width: 74px;
  min-width: 74px;
  padding: 0 12px;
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
  height: var(--payment-filter-height);
  min-height: var(--payment-filter-height);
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
  height: calc(var(--payment-filter-height) - 2px);
  line-height: calc(var(--payment-filter-height) - 2px);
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
  height: calc(var(--payment-filter-height) - 2px);
  padding: 0;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: calc(var(--payment-filter-height) - 2px);
}
.filters :deep(.el-range__icon),
.filters :deep(.el-range__close-icon) {
  font-size: 13px;
  line-height: calc(var(--payment-filter-height) - 2px);
}
.row-primary {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.row-secondary {
  margin-top: 3px;
  font-size: 11px;
  color: var(--color-text-muted);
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
.detail-btn.warn {
  border-color: rgba(239, 68, 68, 0.22);
  color: #b91c1c;
  background: rgba(254, 242, 242, 0.85);
}
.detail-btn.warn:hover {
  border-color: rgba(239, 68, 68, 0.4);
  color: #991b1b;
}
.row-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}
.detail-loading {
  font-size: 13px;
  color: var(--color-text-muted);
  padding: 20px 0;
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
.detail-value.mono {
  font-family: var(--font-mono);
}
.refund-tip,
.refund-alert {
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid rgba(245, 158, 11, 0.22);
  background: rgba(245, 158, 11, 0.08);
  color: #9a6700;
  font-size: 12px;
  line-height: 1.6;
}
.form-grid,
.adjust-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.adjust-help-wrap {
  border: 1px solid rgba(148, 163, 184, 0.24);
  border-radius: 10px;
  background: rgba(248, 250, 252, 0.92);
  overflow: hidden;
}
.adjust-help-toggle {
  width: 100%;
  height: 40px;
  padding: 0 14px;
  border: none;
  background: transparent;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  cursor: pointer;
}
.adjust-help-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 0 14px 14px;
  border-top: 1px solid rgba(148, 163, 184, 0.18);
}
.adjust-help-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.adjust-help-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.adjust-help-text {
  font-size: 12px;
  line-height: 1.7;
  color: var(--color-text-muted);
}
.form-meta {
  font-size: 13px;
  color: var(--color-text-secondary);
}
.mono {
  font-family: var(--font-mono);
}
.status-pill {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  font-weight: 500;
}
.status-pill.paid { background: #ecfdf5; color: var(--color-success); }
.status-pill.pending { background: #fffbeb; color: var(--color-warning); }
.status-pill.failed { background: #fef2f2; color: var(--color-danger); }
.status-pill.refunded { background: var(--color-bg-secondary); color: var(--color-text-muted); }
@media (max-width: 900px) {
  .filters {
    grid-template-columns: 1fr;
  }
  .filter-item,
  .filter-item.keyword,
  .filter-item.date-range {
    width: 100%;
  }
  .filter-actions {
    width: 100%;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .filter-btn {
    width: 100%;
  }
  .detail-grid {
    grid-template-columns: 1fr;
  }
  .detail-item-full {
    grid-column: auto;
  }
}
</style>
