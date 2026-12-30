<template>
  <div>
    <div class="page-header">
      <div>
        <h2>用户裂变</h2>
        <p class="page-desc">管理普通用户的邀请码、邀请关系和注册奖励</p>
      </div>
      <button class="btn-primary" @click="reload" :disabled="loading">刷新数据</button>
    </div>

    <div v-if="overviewLoading" class="overview-grid" aria-busy="true" aria-label="正在加载裂变概览">
      <div v-for="item in 4" :key="item" class="overview-card">
        <el-skeleton :rows="2" animated />
      </div>
    </div>
    <div v-else class="overview-grid">
      <div class="overview-card">
        <span>邀请码</span>
        <strong>{{ overview.total_codes || 0 }}</strong>
        <small>启用 {{ overview.active_codes || 0 }} 个</small>
      </div>
      <div class="overview-card">
        <span>邀请关系</span>
        <strong>{{ overview.total_relations || 0 }}</strong>
        <small>注册成功后写入</small>
      </div>
      <div class="overview-card">
        <span>已发奖励</span>
        <strong>¥{{ formatMoney(overview.reward_amount) }}</strong>
        <small>{{ overview.applied_rewards || 0 }} 笔</small>
      </div>
      <div class="overview-card">
        <span>奖励处理</span>
        <strong>{{ (overview.revoked_rewards || 0) + (overview.blocked_rewards || 0) + (overview.pending_rewards || 0) }}</strong>
        <small>延迟 {{ overview.pending_rewards || 0 }} / 拦截 {{ overview.blocked_rewards || 0 }} / 撤销 {{ overview.revoked_rewards || 0 }}</small>
      </div>
    </div>

    <div class="content-card">
      <div class="admin-toolbar">
        <div class="tab-row">
          <button :class="['tab-btn', { active: activeTab === 'codes' }]" @click="switchTab('codes')">邀请码</button>
          <button :class="['tab-btn', { active: activeTab === 'relations' }]" @click="switchTab('relations')">邀请用户</button>
          <button :class="['tab-btn', { active: activeTab === 'rewards' }]" @click="switchTab('rewards')">奖励记录</button>
        </div>
        <div class="filter-row">
          <input v-model.trim="filters.q" class="search-input" placeholder="搜索邀请人、邮箱或邀请码" @keyup.enter="loadActive" />
          <select v-model="filters.status" class="status-select">
            <option value="">全部状态</option>
            <option v-for="item in statusOptions" :key="item.value" :value="item.value">{{ item.label }}</option>
          </select>
          <select v-if="activeTab !== 'codes'" v-model="filters.risk_level" class="status-select">
            <option value="">全部风险</option>
            <option value="normal">正常</option>
            <option value="suspicious">可疑</option>
            <option value="high">高危</option>
          </select>
          <button class="btn-action" @click="loadActive">查询</button>
          <button class="btn-action ghost" @click="resetFilters">重置</button>
        </div>
      </div>

      <div class="card-body">
        <TableSkeleton v-if="loading" :rows="6" :columns="[1.6, 1.2, 1, 1, 1.2, 1.2]" />
        <template v-else>
        <div v-if="activeTab === 'codes'" class="table-hint">
          这里只显示已生成邀请码的用户。停用只会让该邀请码和二维码失效，不会停用用户账号；历史邀请和奖励仍保留。被邀请注册进来的用户请查看“邀请用户”。
        </div>
        <table v-if="activeTab === 'codes'" class="data-table">
          <thead>
            <tr>
              <th>邀请码所属用户</th>
              <th>邀请码</th>
              <th>邀请人数</th>
              <th>状态</th>
              <th>最近使用</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="row.id" class="data-row">
              <td>
                <div class="user-cell">
                  <strong>{{ row.owner_username }}</strong>
                  <span>{{ row.owner_email }}</span>
                </div>
              </td>
              <td><span class="cell-mono">{{ row.invite_code }}</span></td>
              <td>{{ row.invited_count }}</td>
              <td><span class="status-pill" :class="row.status">{{ codeStatusText(row.status) }}</span></td>
              <td>{{ formatDate(row.last_used_at) }}</td>
              <td>
                <button v-if="row.status === 'active'" class="btn-table danger" @click="disableCode(row)">停用</button>
                <button v-else class="btn-table" @click="enableCode(row)">启用</button>
              </td>
            </tr>
            <tr v-if="!rows.length">
              <td colspan="6" class="table-empty">暂无邀请码</td>
            </tr>
          </tbody>
        </table>

        <table v-else-if="activeTab === 'relations'" class="data-table">
          <thead>
            <tr>
              <th>邀请人</th>
              <th>被邀请人</th>
              <th>邀请码</th>
              <th>注册时间</th>
              <th>IP</th>
              <th>风险</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="row.id" class="data-row">
              <td>{{ row.inviter_username }}</td>
              <td>
                <div class="user-cell">
                  <strong>{{ row.invitee_username }}</strong>
                  <span>{{ row.invitee_email }}</span>
                </div>
              </td>
              <td><span class="cell-mono">{{ row.invite_code }}</span></td>
              <td>{{ formatDate(row.registered_at) }}</td>
              <td>{{ row.client_ip || '-' }}</td>
              <td>
                <span class="status-pill" :class="`risk-${row.risk_level || 'normal'}`">{{ riskText(row.risk_level) }}</span>
                <div v-if="riskReasonText(row)" class="risk-reason">{{ riskReasonText(row) }}</div>
              </td>
              <td><span class="status-pill" :class="row.status">{{ relationStatusText(row.status) }}</span></td>
            </tr>
            <tr v-if="!rows.length">
              <td colspan="7" class="table-empty">暂无邀请关系</td>
            </tr>
          </tbody>
        </table>

        <table v-else class="data-table">
          <thead>
            <tr>
              <th>邀请人</th>
              <th>被邀请人</th>
              <th>金额</th>
              <th>风险</th>
              <th>状态</th>
              <th>入账时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="row.id" class="data-row">
              <td>{{ row.inviter_username }}</td>
              <td>{{ row.invitee_username }}</td>
              <td><span class="cell-mono amount">¥{{ formatMoney(row.amount) }}</span></td>
              <td>
                <span class="status-pill" :class="`risk-${row.risk_level || 'normal'}`">{{ riskText(row.risk_level) }}</span>
                <div v-if="riskReasonText(row)" class="risk-reason">{{ riskReasonText(row) }}</div>
              </td>
              <td><span class="status-pill" :class="row.status">{{ rewardStatusText(row.status) }}</span></td>
              <td>{{ formatDate(row.applied_at || row.available_at || row.created_at) }}</td>
              <td>
                <button v-if="row.status === 'applied'" class="btn-table danger" @click="revokeReward(row)">撤销</button>
                <span v-else class="muted">{{ rewardActionText(row) }}</span>
              </td>
            </tr>
            <tr v-if="!rows.length">
              <td colspan="7" class="table-empty">暂无奖励记录</td>
            </tr>
          </tbody>
        </table>

        <div class="pager-row">
          <span>共 {{ total }} 条</span>
          <button class="btn-action ghost" :disabled="page <= 1" @click="changePage(page - 1)">上一页</button>
          <span>{{ page }}</span>
          <button class="btn-action ghost" :disabled="page * pageSize >= total" @click="changePage(page + 1)">下一页</button>
        </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import TableSkeleton from '../components/TableSkeleton.vue'
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  disableInviteCode,
  enableInviteCode,
  getInvitationOverview,
  getInviteCodes,
  getInviteRelations,
  getInviteRewards,
  revokeInviteReward,
} from '../api'
import { formatServerDateTime } from '../utils/datetime'

const activeTab = ref('codes')
const overviewLoading = ref(false)
const loading = ref(false)
const overview = ref({})
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const filters = reactive({ q: '', status: '', risk_level: '' })

const statusOptions = computed(() => {
  if (activeTab.value === 'codes') return [
    { value: 'active', label: '启用' },
    { value: 'inactive', label: '停用' },
  ]
  if (activeTab.value === 'relations') return [
    { value: 'valid', label: '有效' },
    { value: 'revoked', label: '已撤销' },
  ]
  return [
    { value: 'applied', label: '已入账' },
    { value: 'pending', label: '延迟中' },
    { value: 'blocked', label: '已拦截' },
    { value: 'revoked', label: '已撤销' },
  ]
})

function formatMoney(value) {
  return Number(value || 0).toFixed(2)
}

function formatDate(value) {
  return formatServerDateTime(value) || '-'
}

function codeStatusText(status) {
  return { active: '启用', inactive: '停用' }[status] || status || '-'
}

function relationStatusText(status) {
  return { valid: '有效', invalid: '无效', revoked: '已撤销' }[status] || status || '-'
}

function rewardStatusText(status) {
  return { applied: '已入账', pending: '延迟中', blocked: '已拦截', revoked: '已撤销' }[status] || status || '-'
}

function riskText(level) {
  return { normal: '正常', suspicious: '可疑', high: '高危' }[level] || '正常'
}

function riskReasonText(row) {
  if ((row?.risk_level || 'normal') === 'normal') return ''
  const raw = row?.risk_reasons
  let reasons = []
  if (Array.isArray(raw)) {
    reasons = raw
  } else if (typeof raw === 'string' && raw.trim()) {
    try {
      const parsed = JSON.parse(raw)
      reasons = Array.isArray(parsed) ? parsed : [raw]
    } catch {
      reasons = [raw]
    }
  }
  const meta = []
  if (row?.email_domain) meta.push(row.email_domain)
  if (row?.device_fingerprint_suffix) meta.push(`设备 ${row.device_fingerprint_suffix}`)
  const text = [...reasons, ...meta].filter(Boolean).join('；')
  return text
}

function rewardActionText(row) {
  if (row?.status === 'pending' && row?.release_condition === 'usage_or_recharge') return '等待成功调用或充值'
  if (row?.status === 'pending') return '到期自动发放'
  if (row?.status === 'blocked') return row.blocked_reason ? `拦截原因：${row.blocked_reason}` : '已拦截'
  if (row?.status === 'revoked') return row.revoke_reason ? `撤销原因：${row.revoke_reason}` : '已撤销'
  return '-'
}

async function loadOverview() {
  overviewLoading.value = true
  try {
    overview.value = await getInvitationOverview()
  } finally {
    overviewLoading.value = false
  }
}

async function loadActive() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize,
      q: filters.q || undefined,
      status: filters.status || undefined,
      risk_level: activeTab.value === 'codes' ? undefined : (filters.risk_level || undefined),
    }
    const loader = activeTab.value === 'codes'
      ? getInviteCodes
      : activeTab.value === 'relations'
        ? getInviteRelations
        : getInviteRewards
    const res = await loader(params)
    rows.value = res.items || []
    total.value = res.total || 0
  } finally {
    loading.value = false
  }
}

async function reload() {
  await Promise.all([loadOverview(), loadActive()])
}

function switchTab(tab) {
  activeTab.value = tab
  page.value = 1
  filters.status = ''
  filters.risk_level = ''
  loadActive()
}

function resetFilters() {
  filters.q = ''
  filters.status = ''
  filters.risk_level = ''
  page.value = 1
  loadActive()
}

function changePage(nextPage) {
  page.value = nextPage
  loadActive()
}

async function disableCode(row) {
  await ElMessageBox.confirm(
    `确定停用邀请码 ${row.invite_code}？停用后该用户仍可正常登录和查看历史数据，但新的扫码或邀请链接注册不会再绑定到这个邀请码。`,
    '停用邀请码（不影响用户登录）'
  )
  await disableInviteCode(row.id)
  ElMessage.success('已停用')
  await reload()
}

async function enableCode(row) {
  await enableInviteCode(row.id)
  ElMessage.success('已启用')
  await reload()
}

async function revokeReward(row) {
  const result = await ElMessageBox.prompt('请输入撤销原因。撤销会从邀请人的个人余额中扣回同等金额。', '撤销邀请奖励', {
    confirmButtonText: '撤销',
    cancelButtonText: '取消',
    inputPattern: /\S{2,}/,
    inputErrorMessage: '请填写至少 2 个字符的原因',
  })
  await revokeInviteReward(row.id, { reason: result.value })
  ElMessage.success('奖励已撤销')
  await reload()
}

onMounted(reload)
</script>

<style scoped>
.btn-primary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 34px;
  padding: 0 16px;
  border: none;
  border-radius: 8px;
  background: var(--color-primary);
  color: #fff;
  font-weight: 600;
  cursor: pointer;
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
  margin-bottom: 16px;
}

.overview-card {
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 18px 20px;
}

.overview-card span,
.overview-card small,
.muted {
  color: var(--color-text-muted);
  font-size: 12px;
}

.overview-card strong {
  display: block;
  margin: 8px 0 4px;
  font-family: var(--font-mono);
  font-size: 28px;
  font-weight: 800;
  color: var(--color-text-primary);
  letter-spacing: 0;
}

.admin-toolbar {
  padding: 16px 20px;
  border-bottom: 1px solid var(--color-border-light);
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.table-hint {
  margin: 0;
  padding: 12px 20px 14px;
  border-bottom: 1px solid var(--color-border-light);
  background: #fafafa;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.6;
}

.tab-row,
.filter-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}

.tab-btn {
  height: 34px;
  padding: 0 14px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  color: var(--color-text-secondary);
  font-weight: 600;
  cursor: pointer;
}

.tab-btn.active {
  border-color: rgba(124, 58, 237, 0.28);
  background: rgba(124, 58, 237, 0.08);
  color: var(--color-primary);
}

.search-input,
.status-select {
  height: 34px;
  box-sizing: border-box;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  color: var(--color-text-primary);
  font-size: 13px;
  padding: 0 12px;
}

.search-input {
  flex: 1 1 360px;
  min-width: 260px;
  max-width: 420px;
}

.status-select {
  min-width: 108px;
}

.btn-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 34px;
  min-width: 64px;
  box-sizing: border-box;
  padding: 0 14px;
  border: 1px solid var(--color-primary);
  border-radius: 8px;
  background: var(--color-primary);
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}

.btn-action:hover {
  opacity: 0.92;
}

.btn-action:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.user-cell {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.user-cell span {
  color: var(--color-text-muted);
  font-size: 12px;
}

.amount {
  color: #059669;
  font-weight: 700;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  background: #f1f5f9;
  color: var(--color-text-muted);
}

.status-pill.active,
.status-pill.valid,
.status-pill.applied {
  background: #ecfdf5;
  color: #059669;
}

.status-pill.inactive,
.status-pill.revoked {
  background: #fef2f2;
  color: #dc2626;
}

.status-pill.blocked {
  background: #fffbeb;
  color: #d97706;
}

.status-pill.pending,
.status-pill.risk-suspicious {
  background: #fff7ed;
  color: #ea580c;
}

.status-pill.risk-normal {
  background: #ecfdf5;
  color: #059669;
}

.status-pill.risk-high {
  background: #fef2f2;
  color: #dc2626;
}

.risk-reason {
  max-width: 240px;
  margin-top: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
  word-break: break-word;
}

.btn-table {
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: 7px;
  background: #fff;
  color: var(--color-text-secondary);
  cursor: pointer;
  font-weight: 600;
}

.btn-table.danger {
  color: #dc2626;
}

.pager-row {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 10px;
  padding: 14px 20px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.btn-action.ghost {
  background: #fff;
  border-color: var(--color-border);
  color: var(--color-text-secondary);
}

.btn-action.ghost:hover {
  background: var(--color-bg-hover);
  color: var(--color-text-primary);
}

@media (max-width: 1080px) {
  .overview-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 640px) {
  .overview-grid {
    grid-template-columns: 1fr;
  }
}
</style>
