<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">异常对账</h2>
        <p class="page-desc">扫描收费、供应商成本和长任务状态不一致的问题单</p>
      </div>
      <DarkSelect v-model="days" :options="daysOptions" style="width:120px" :filterable="false" @change="load" />
    </div>

    <div v-if="loading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载异常对账">
      <MetricCardsSkeleton :count="4" />
      <el-skeleton :rows="8" animated />
    </div>
    <div v-else>
      <div class="grid-4" style="margin-bottom:20px">
        <div class="metric-card">
          <div class="metric-label">异常总数</div>
          <div class="metric-value" :class="visibleTotalIssues > 0 ? 'text-danger' : ''">{{ visibleTotalIssues }}</div>
          <div class="metric-sub">{{ data.summary.days }} 天范围</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">供应商未给平台退款</div>
          <div class="metric-value" :class="data.summary.failed_task_cost_not_reversed > 0 ? 'text-danger' : ''">{{ data.summary.failed_task_cost_not_reversed }}</div>
          <div class="metric-sub">按供应商定价估算，平台未收到退款</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">平台未给用户退款</div>
          <div class="metric-value" :class="data.summary.failed_task_charge_pending_refund > 0 ? 'text-danger' : ''">{{ data.summary.failed_task_charge_pending_refund }}</div>
          <div class="metric-sub">失败任务用户侧未退费</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">亏本请求</div>
          <div class="metric-value" :class="data.summary.unprofitable_requests > 0 ? 'text-danger' : ''">{{ data.summary.unprofitable_requests }}</div>
          <div class="metric-sub">供应商成本高于收入</div>
        </div>
      </div>

      <div class="issue-tabs">
        <button class="issue-tab" :class="{ active: activeIssueTab === 'failed_task_charge_pending_refund' }" @click="activeIssueTab = 'failed_task_charge_pending_refund'">
          平台未给用户退款
          <span class="issue-tab-count">{{ data.summary.failed_task_charge_pending_refund || 0 }}</span>
        </button>
        <button class="issue-tab" :class="{ active: activeIssueTab === 'failed_task_cost_not_reversed' }" @click="activeIssueTab = 'failed_task_cost_not_reversed'">
          供应商未给平台退款
          <span class="issue-tab-count">{{ data.summary.failed_task_cost_not_reversed || 0 }}</span>
        </button>
        <button class="issue-tab" :class="{ active: activeIssueTab === 'unprofitable_requests' }" @click="activeIssueTab = 'unprofitable_requests'">
          亏本请求
          <span class="issue-tab-count">{{ data.summary.unprofitable_requests || 0 }}</span>
        </button>
      </div>

      <div v-if="activeIssueTab === 'failed_task_charge_pending_refund'" class="content-card" style="margin-bottom:20px">
        <div class="card-header">
          <div>
            <h3>失败任务平台未给用户退款</h3>
            <div class="card-sub">说明：任务已失败或取消，但平台仍保留了用户侧收费，当前未发现足额退款流水。这是平台用户账问题。</div>
          </div>
        </div>
        <div class="card-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>状态</th>
                <th>模型</th>
                <th>供应商</th>
                <th>任务状态</th>
                <th class="right">收费</th>
                <th class="right">成本</th>
                <th>任务ID</th>
                <th>处理信息</th>
                <th>处理</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in data.failed_task_charge_pending_refund" :key="row.task_id" class="data-row">
                <td><span class="cell-muted">{{ formatTime(row.created_at) }}</span></td>
                <td><span class="issue-tag" :class="statusClass(row.pool_status)">{{ statusLabel(row.pool_status) }}</span></td>
                <td><span class="cell-name">{{ row.model || row.task_type }}</span></td>
                <td><span class="cell-text">{{ row.channel }}</span></td>
                <td><span class="issue-tag danger">{{ row.task_status }}</span></td>
                <td class="right cell-mono">¥{{ Number(row.charge || 0).toFixed(6) }}</td>
                <td class="right cell-mono">¥{{ Number(row.cost || 0).toFixed(6) }}</td>
                <td><span class="cell-mono cell-break">{{ row.task_id }}</span></td>
                <td><span class="cell-note">{{ formatHandling(row) }}</span></td>
                <td>
                  <div class="action-group">
                    <router-link to="/task-center">
                      <button class="btn-ghost">看任务</button>
                    </router-link>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'processing')" :disabled="!row.pool_id || updating[row.pool_id]">处理中</button>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'resolved')" :disabled="!row.pool_id || updating[row.pool_id]">已解决</button>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'ignored')" :disabled="!row.pool_id || updating[row.pool_id]">忽略</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!data.failed_task_charge_pending_refund.length">
                <td colspan="10" class="table-empty">暂无异常</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="activeIssueTab === 'failed_task_cost_not_reversed'" class="content-card" style="margin-bottom:20px">
        <div class="card-header">
          <div>
            <h3>失败任务供应商未给平台退款</h3>
            <div class="card-sub">说明：长任务已失败或取消，按供应商定价估算，这笔供应商成本仍记在平台账上，可视为供应商未给平台退款。当前是基于平台内部成本估算判断，不代表已拿到上游真实退款接口结果。</div>
          </div>
        </div>
        <div class="card-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>状态</th>
                <th>模型</th>
                <th>供应商</th>
                <th>任务状态</th>
                <th>成本状态</th>
                <th class="right">供应商成本</th>
                <th>任务ID</th>
                <th>处理信息</th>
                <th>处理</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in data.failed_task_cost_not_reversed" :key="row.task_id" class="data-row">
                <td><span class="cell-muted">{{ formatTime(row.created_at) }}</span></td>
                <td><span class="issue-tag" :class="statusClass(row.pool_status)">{{ statusLabel(row.pool_status) }}</span></td>
                <td><span class="cell-name">{{ row.model || row.task_type }}</span></td>
                <td><span class="cell-text">{{ row.channel }}</span></td>
                <td><span class="issue-tag danger">{{ row.task_status }}</span></td>
                <td><span class="issue-tag warning">{{ channelCostStatusLabel(row.channel_cost_status) }}</span></td>
                <td class="right cell-mono">¥{{ Number(row.channel_cost || 0).toFixed(6) }}</td>
                <td><span class="cell-mono cell-break">{{ row.task_id }}</span></td>
                <td><span class="cell-note">{{ formatHandling(row) }}</span></td>
                <td>
                  <div class="action-group">
                    <router-link to="/task-center">
                      <button class="btn-ghost">看任务</button>
                    </router-link>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'processing')" :disabled="!row.pool_id || updating[row.pool_id]">处理中</button>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'resolved')" :disabled="!row.pool_id || updating[row.pool_id]">已解决</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!data.failed_task_cost_not_reversed.length">
                <td colspan="10" class="table-empty">暂无异常</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="activeIssueTab === 'unprofitable_requests'" class="content-card">
        <div class="card-header">
          <div>
            <h3>亏本请求</h3>
            <div class="card-sub">说明：已确认供应商成本高于平台收入，优先检查模型售价和上游成本同步</div>
          </div>
        </div>
        <div class="card-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>状态</th>
                <th>模型</th>
                <th>归属</th>
                <th class="right">收入</th>
                <th class="right">供应商成本</th>
                <th class="right">利润</th>
                <th>供应商</th>
                <th>处理信息</th>
                <th>处理</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in data.unprofitable_requests" :key="row.request_id" class="data-row">
                <td><span class="cell-muted">{{ formatTime(row.created_at) }}</span></td>
                <td><span class="issue-tag" :class="statusClass(row.pool_status)">{{ statusLabel(row.pool_status) }}</span></td>
                <td><span class="cell-name">{{ row.model }}</span></td>
                <td><span class="cell-text">{{ row.actor }}</span></td>
                <td class="right cell-mono">¥{{ Number(row.charge || 0).toFixed(6) }}</td>
                <td class="right cell-mono">¥{{ Number(row.channel_cost || 0).toFixed(6) }}</td>
                <td class="right"><span class="cell-mono text-danger">¥{{ Number(row.profit || 0).toFixed(6) }}</span></td>
                <td><span class="cell-text">{{ (row.channels || []).join(' / ') || '-' }}</span></td>
                <td><span class="cell-note">{{ formatHandling(row) }}</span></td>
                <td>
                  <div class="action-group">
                    <router-link to="/dashboard">
                      <button class="btn-ghost">看仪表盘</button>
                    </router-link>
                    <router-link :to="`/published-models?model=${encodeURIComponent(row.model || '')}`">
                      <button class="btn-ghost">看模型</button>
                    </router-link>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'processing')" :disabled="!row.pool_id || updating[row.pool_id]">处理中</button>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'ignored')" :disabled="!row.pool_id || updating[row.pool_id]">忽略</button>
                    <button class="btn-ghost" @click="setIssueStatus(row, 'resolved')" :disabled="!row.pool_id || updating[row.pool_id]">已解决</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!data.unprofitable_requests.length">
                <td colspan="10" class="table-empty">暂无异常</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getReconciliationAnalysis, updateReconciliationIssueStatus } from '../api'
import DarkSelect from '../components/DarkSelect.vue'
import MetricCardsSkeleton from '../components/MetricCardsSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'

const daysOptions = [
  { value: 7, label: '近 7 天' },
  { value: 30, label: '近 30 天' },
  { value: 90, label: '近 90 天' },
]

const days = ref(30)
const loading = ref(false)
const activeIssueTab = ref('failed_task_charge_pending_refund')
const updating = reactive({})
const data = reactive({
  summary: {
    total_issues: 0,
    failed_task_charge_pending_refund: 0,
    failed_task_cost_not_reversed: 0,
    unprofitable_requests: 0,
    days: 30,
  },
  failed_task_charge_pending_refund: [],
  failed_task_cost_not_reversed: [],
  unprofitable_requests: [],
})

const visibleTotalIssues = computed(() =>
  Number(data.summary.failed_task_charge_pending_refund || 0)
  + Number(data.summary.failed_task_cost_not_reversed || 0)
  + Number(data.summary.unprofitable_requests || 0)
)

function formatTime(iso) {
  return formatServerDateTime(iso) || '-'
}

function formatHandling(row) {
  if (!row?.handled_by && !row?.handling_note) return '-'
  const who = row.handled_by || '未记录'
  const note = row.handling_note || '无备注'
  return `${who}: ${note}`
}

function statusLabel(status) {
  return {
    open: '待处理',
    processing: '处理中',
    resolved: '已解决',
    ignored: '已忽略',
  }[status] || '待处理'
}

function statusClass(status) {
  return {
    open: 'danger',
    processing: 'warning',
    resolved: 'resolved',
    ignored: 'ignored',
  }[status] || 'danger'
}

function channelCostStatusLabel(status) {
  return {
    estimated: '预估中',
    confirmed: '已确认',
    reversed: '已回退',
    failed: '失败',
  }[status] || (status || '-')
}

async function setIssueStatus(row, status) {
  if (!row?.pool_id) return
  updating[row.pool_id] = true
  try {
    const note = await ElMessageBox.prompt('可选填写处理备注，便于后续追踪', '处理备注', {
      confirmButtonText: '提交',
      cancelButtonText: '取消',
      inputValue: row.handling_note || '',
      inputPlaceholder: '例如：已核对上游账单，确认误报',
    }).then(({ value }) => value).catch(() => null)
    if (note === null) {
      updating[row.pool_id] = false
      return
    }
    const res = await updateReconciliationIssueStatus(row.pool_id, status, note)
    row.pool_status = status
    row.handling_note = res.handling_note || note || ''
    row.handled_at = res.handled_at || new Date().toISOString()
    ElMessage.success('状态已更新')
  } catch (e) {
    console.warn('update issue status failed', e)
  } finally {
    updating[row.pool_id] = false
  }
}

async function load() {
  loading.value = true
  try {
    const res = await getReconciliationAnalysis({ days: days.value })
    Object.assign(data.summary, res.summary || {})
    data.failed_task_charge_pending_refund = res.failed_task_charge_pending_refund || []
    data.failed_task_cost_not_reversed = res.failed_task_cost_not_reversed || []
    data.unprofitable_requests = res.unprofitable_requests || []
  } catch (e) {
    console.warn('load reconciliation failed', e)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.text-danger { color: var(--color-danger); }
.card-sub { font-size: 12px; color: var(--color-text-secondary); margin-top: 4px; }
.cell-mono { font-family: var(--font-mono); font-size: 12px; }
.cell-text { color: var(--color-text-secondary); }
.cell-muted { color: var(--color-text-muted); font-size: 12px; }
.cell-note { color: var(--color-text-muted); font-size: 12px; line-height: 1.4; }
.cell-break { word-break: break-all; }
.issue-tabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.issue-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}
.issue-tab:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.issue-tab.active {
  border-color: var(--color-primary);
  background: rgba(124, 58, 237, 0.08);
  color: var(--color-primary);
}
.issue-tab-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.06);
  font-size: 11px;
  font-family: var(--font-mono);
}
.btn-ghost {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0 10px;
  height: 28px;
  background: transparent;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 500;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
}
.btn-ghost:hover { border-color: var(--color-border); color: var(--color-text-primary); background: var(--color-bg-hover); }
.action-group { display: flex; gap: 6px; flex-wrap: wrap; }
.issue-tag {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
}
.issue-tag.danger { color: #dc2626; background: rgba(220, 38, 38, 0.08); }
.issue-tag.warning { color: #d97706; background: rgba(217, 119, 6, 0.10); }
.issue-tag.resolved { color: #059669; background: rgba(5, 150, 105, 0.10); }
.issue-tag.ignored { color: #64748b; background: rgba(100, 116, 139, 0.10); }
</style>
