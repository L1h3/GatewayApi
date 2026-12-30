<template>
  <div class="audit-page">
    <div class="page-header audit-header">
      <div>
        <h2 class="page-title">审计日志</h2>
        <p class="page-desc">记录平台操作、登录认证与关键账号行为，便于安全审查和问题追溯</p>
      </div>
    </div>

    <div class="category-tabs" role="tablist" aria-label="审计日志分类">
      <button
        v-for="item in categoryOptions"
        :key="item.value"
        type="button"
        role="tab"
        :aria-selected="filter.category === item.value"
        class="category-tab"
        :class="{ active: filter.category === item.value }"
        @click="setCategory(item.value)"
      >
        <span class="tab-label">{{ item.label }}</span>
        <span class="tab-desc">{{ item.desc }}</span>
      </button>
    </div>

    <div class="filter-bar">
      <DarkSelect
        v-model="filter.action"
        :options="actionFilterOptions"
        placeholder="操作类型"
        class="filter-action"
        @change="load"
      />
      <el-input
        v-model="filter.keyword"
        placeholder="搜索操作者、对象、详情或 IP"
        clearable
        class="filter-keyword"
        @clear="load"
        @keyup.enter="load"
      />
      <div class="filter-date-group">
        <el-date-picker
          v-model="startDate"
          type="date"
          value-format="YYYY-MM-DD"
          placeholder="开始日期"
          class="filter-date-input"
          clearable
          @change="load"
        />
        <span class="date-separator">至</span>
        <el-date-picker
          v-model="endDate"
          type="date"
          value-format="YYYY-MM-DD"
          placeholder="结束日期"
          class="filter-date-input"
          clearable
          @change="load"
        />
      </div>
      <button type="button" class="filter-btn primary" @click="load">查询</button>
      <button type="button" class="filter-btn" @click="resetFilters">重置</button>
    </div>

    <div class="audit-panel">
      <TableSkeleton v-if="loading" :rows="8" :columns="[1, 0.8, 1.2, 1.4, 1.4, 1.8, 0.8]" />
      <table v-else class="audit-table">
        <thead>
          <tr>
            <th class="col-time">时间</th>
            <th class="col-category">分类</th>
            <th class="col-action">操作</th>
            <th class="col-user">操作者/用户</th>
            <th class="col-target">对象</th>
            <th class="col-detail">详情</th>
            <th class="col-ip">IP</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in logs"
            :key="row.id"
            class="audit-row"
            :class="{ expandable: isExpandable(row), expanded: expandedId === row.id }"
            @click="toggleExpand(row)"
          >
            <td><span class="cell-time">{{ formatServerDateTime(row.created_at) }}</span></td>
            <td>
              <span class="category-pill" :class="categoryClass(row.action)">
                {{ categoryLabel(categoryOf(row.action)) }}
              </span>
            </td>
            <td>
              <span class="action-badge" :class="actionBadgeClass(row.action)" :title="actionLabel(row.action)">
                <i class="badge-dot"></i>
                <span class="action-label">{{ actionLabel(row.action) }}</span>
              </span>
            </td>
            <td><span class="cell-primary">{{ row.username || '-' }}</span></td>
            <td><span class="cell-target">{{ targetLabel(row) }}</span></td>
            <td>
              <template v-if="row.action === 'update_settings'">
                <div class="detail-summary">
                  <span v-for="item in settingsSummary(row.detail)" :key="item.label" class="change-tag">
                    <span class="change-label">{{ item.label }}</span>
                    <span class="change-val">{{ item.oldVal }}</span>
                    <span class="change-arrow">到</span>
                    <span class="change-val change-val-new">{{ item.newVal }}</span>
                  </span>
                  <span v-if="settingsOverflow(row.detail) > 0" class="more-hint">共{{ parseSettingsDetail(row.detail).length }}项</span>
                </div>
                <div v-if="expandedId === row.id" class="detail-expanded">
                  <div v-for="(item, i) in parseSettingsDetail(row.detail)" :key="item.label" class="tl-item">
                    <div class="tl-dot-col">
                      <span class="tl-dot"></span>
                      <span v-if="i < parseSettingsDetail(row.detail).length - 1" class="tl-line"></span>
                    </div>
                    <div class="tl-body">
                      <span class="tl-label">{{ item.label }}</span>
                      <span class="tl-val">{{ item.oldVal }}</span>
                      <span class="tl-arrow">到</span>
                      <span class="tl-val tl-val-new">{{ item.newVal }}</span>
                    </div>
                  </div>
                </div>
              </template>
              <span v-else class="cell-detail">{{ formatPlainDetail(row) }}</span>
            </td>
            <td><code class="cell-code">{{ row.ip || '-' }}</code></td>
          </tr>
          <tr v-if="!logs.length && !loading">
            <td colspan="7" class="table-empty">暂无审计日志</td>
          </tr>
        </tbody>
      </table>

      <div class="pagination-wrap">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          small
          @current-change="loadLogs"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { getAuditLogs } from '../api'
import DarkSelect from '../components/DarkSelect.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'

const SUMMARY_MAX = 2
const pageSize = 50

const AUTH_ACTIONS = new Set([
  'login',
  'change_password',
  'reset_password',
  'password_reset',
  'password_reset_send_code',
  'register_send_code',
  'self_register',
  'self_register_invite_code',
  'self_register_ref_code',
  'legal_consent',
])
const CONFIG_ACTIONS = new Set(['update_settings'])
const BILLING_ACTIONS = new Set([
  'recharge_org',
  'manual_balance_adjust',
  'refund_payment',
  'billing_terms_consent',
  'generate_distribution_settlement',
  'confirm_distribution_settlement',
  'mark_distribution_settlement_paid',
  'defer_distribution_settlement',
  'void_distribution_settlement',
  'delete_distribution_settlement',
  'upload_distribution_settlement_attachment',
  'delete_distribution_settlement_attachment',
])

const logs = ref([])
const loading = ref(false)
const page = ref(1)
const total = ref(0)
const startDate = ref(null)
const endDate = ref(null)
const expandedId = ref(null)
const filter = reactive({ category: 'all', action: '', keyword: '' })

const categoryOptions = [
  { value: 'all', label: '全部', desc: '所有关键行为' },
  { value: 'platform', label: '平台操作', desc: '组织、用户、供应商、分销等管理动作' },
  { value: 'auth', label: '登录认证', desc: '登录、密码、注册与账号确认' },
  { value: 'config', label: '配置变更', desc: '系统设置、告警与计费参数' },
  { value: 'billing', label: '资金账务', desc: '充值、退款、余额与结算动作' },
]

const actionTypes = [
  { value: 'login', label: '用户登录', category: 'auth' },
  { value: 'change_password', label: '修改密码', category: 'auth' },
  { value: 'reset_password', label: '重置密码', category: 'auth' },
  { value: 'password_reset', label: '密码重置成功', category: 'auth' },
  { value: 'password_reset_send_code', label: '发送重置验证码', category: 'auth' },
  { value: 'register_send_code', label: '发送注册验证码', category: 'auth' },
  { value: 'self_register', label: '自助注册', category: 'auth' },
  { value: 'self_register_invite_code', label: '邀请码注册', category: 'auth' },
  { value: 'self_register_ref_code', label: '推广码注册', category: 'auth' },
  { value: 'legal_consent', label: '同意协议', category: 'auth' },
  { value: 'create_org', label: '创建组织', category: 'platform' },
  { value: 'delete_org', label: '删除组织', category: 'platform' },
  { value: 'create_channel', label: '创建供应商', category: 'platform' },
  { value: 'delete_channel', label: '删除供应商', category: 'platform' },
  { value: 'toggle_user', label: '用户状态变更', category: 'platform' },
  { value: 'create_distribution_source', label: '创建推广来源', category: 'platform' },
  { value: 'update_distribution_source', label: '更新推广来源', category: 'platform' },
  { value: 'delete_distribution_source', label: '删除推广来源', category: 'platform' },
  { value: 'enable_distribution_source', label: '启用推广来源', category: 'platform' },
  { value: 'disable_distribution_source', label: '停用推广来源', category: 'platform' },
  { value: 'bind_user_attribution', label: '绑定用户归因', category: 'platform' },
  { value: 'rebind_user_attribution', label: '改绑用户归因', category: 'platform' },
  { value: 'delete_user_attribution', label: '删除用户归因', category: 'platform' },
  { value: 'create_distribution_user_role', label: '创建分销身份', category: 'platform' },
  { value: 'update_distribution_user_role', label: '更新分销身份', category: 'platform' },
  { value: 'delete_distribution_user_role', label: '删除分销身份', category: 'platform' },
  { value: 'enable_user_invite_code', label: '启用邀请码', category: 'platform' },
  { value: 'disable_user_invite_code', label: '停用邀请码', category: 'platform' },
  { value: 'revoke_user_invite_reward', label: '撤销邀请奖励', category: 'platform' },
  { value: 'update_settings', label: '修改系统设置', category: 'config' },
  { value: 'recharge_org', label: '组织充值', category: 'billing' },
  { value: 'manual_balance_adjust', label: '手动调账', category: 'billing' },
  { value: 'refund_payment', label: '支付退款', category: 'billing' },
  { value: 'billing_terms_consent', label: '同意充值规则', category: 'billing' },
  { value: 'generate_distribution_settlement', label: '生成分销结算', category: 'billing' },
  { value: 'confirm_distribution_settlement', label: '确认分销结算', category: 'billing' },
  { value: 'mark_distribution_settlement_paid', label: '标记结算已付', category: 'billing' },
  { value: 'defer_distribution_settlement', label: '延期分销结算', category: 'billing' },
  { value: 'void_distribution_settlement', label: '作废分销结算', category: 'billing' },
  { value: 'delete_distribution_settlement', label: '删除分销结算', category: 'billing' },
  { value: 'upload_distribution_settlement_attachment', label: '上传结算附件', category: 'billing' },
  { value: 'delete_distribution_settlement_attachment', label: '删除结算附件', category: 'billing' },
]

const actionLabelMap = Object.fromEntries(actionTypes.map(item => [item.value, item.label]))
const roleLabels = { super_admin: '超级管理员', org_admin: '组织管理员', user: '普通用户' }
const settingLabels = {
  markup_rate: '计费倍率',
  allow_register: '自助注册',
  default_rpm: '默认RPM',
  default_quota: '默认额度',
  experience_gift_amount: '开户体验金',
  maintenance_mode: '维护模式',
  site_name: '站点名称',
  alert_webhook: 'Webhook',
  alert_webhook_type: 'Webhook类型',
  alert_low_balance_enabled: '组织低余额告警开关',
  alert_low_balance: '组织低余额阈值',
  alert_user_low_balance_enabled: '普通用户低余额告警开关',
  alert_user_low_balance: '普通用户低余额阈值',
  log_request_body: '记录请求体',
}

const actionFilterOptions = computed(() => {
  const options = filter.category === 'all'
    ? actionTypes
    : actionTypes.filter(item => item.category === filter.category)
  return [{ value: '', label: '全部操作' }, ...options]
})

watch(() => filter.category, () => {
  if (filter.action) {
    const selected = actionTypes.find(item => item.value === filter.action)
    if (selected && filter.category !== 'all' && selected.category !== filter.category) {
      filter.action = ''
    }
  }
})

function setCategory(category) {
  if (filter.category === category) return
  filter.category = category
  page.value = 1
  loadLogs()
}

function categoryOf(action) {
  if (AUTH_ACTIONS.has(action)) return 'auth'
  if (CONFIG_ACTIONS.has(action)) return 'config'
  if (BILLING_ACTIONS.has(action)) return 'billing'
  return 'platform'
}

function categoryLabel(category) {
  return categoryOptions.find(item => item.value === category)?.label || '平台操作'
}

function categoryClass(action) {
  return `cat-${categoryOf(action)}`
}

function actionLabel(action) {
  return actionLabelMap[action] || action || '-'
}

function actionBadgeClass(action) {
  const category = categoryOf(action)
  if (String(action || '').startsWith('delete') || action === 'refund_payment' || action === 'void_distribution_settlement') return 'badge-rose'
  if (category === 'billing') return 'badge-green'
  if (category === 'config') return 'badge-amber'
  if (category === 'auth') return 'badge-violet'
  return 'badge-blue'
}

function fmtVal(v) {
  if (v === true || v === 'true' || v === 'True') return '开启'
  if (v === false || v === 'false' || v === 'False') return '关闭'
  if (v === null || v === undefined || v === '') return '-'
  return String(v)
}

function parseSettingsDetail(detail) {
  try {
    const obj = JSON.parse(detail)
    return Object.entries(obj).map(([key, ch]) => ({
      label: settingLabels[key] || key,
      oldVal: fmtVal(ch.old),
      newVal: fmtVal(ch.new),
    }))
  } catch {
    return []
  }
}

function settingsSummary(detail) {
  return parseSettingsDetail(detail).slice(0, SUMMARY_MAX)
}

function settingsOverflow(detail) {
  return Math.max(parseSettingsDetail(detail).length - SUMMARY_MAX, 0)
}

function isExpandable(row) {
  return row.action === 'update_settings' && parseSettingsDetail(row.detail).length > SUMMARY_MAX
}

function toggleExpand(row) {
  if (!isExpandable(row)) return
  expandedId.value = expandedId.value === row.id ? null : row.id
}

function targetLabel(row) {
  if (row.target_name) return row.target_name
  if (row.target_type) return targetTypeLabel(row.target_type)
  return '-'
}

function targetTypeLabel(type) {
  const labels = {
    user: '用户',
    org: '组织',
    organization: '组织',
    channel: '供应商',
    settings: '系统设置',
    register: '注册',
    payment: '支付',
    distribution_source: '推广来源',
    distribution_settlement: '分销结算',
  }
  return labels[type] || type
}

function tryParseJson(raw) {
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function formatJsonDetail(obj) {
  const keys = ['result', 'email_domain', 'reason', 'amount', 'status', 'source', 'invite_code', 'ref_code']
  const parts = keys
    .filter(key => obj[key] !== undefined && obj[key] !== null && obj[key] !== '')
    .map(key => `${jsonKeyLabel(key)}: ${fmtVal(obj[key])}`)
  return parts.length ? parts.join('，') : JSON.stringify(obj)
}

function jsonKeyLabel(key) {
  return {
    result: '结果',
    email_domain: '邮箱域',
    reason: '原因',
    amount: '金额',
    status: '状态',
    source: '来源',
    invite_code: '邀请码',
    ref_code: '推广码',
  }[key] || key
}

function formatPlainDetail(row) {
  const raw = row.detail || ''
  if (!raw) return '-'
  if (row.action === 'login') {
    const match = raw.match(/角色:\s*(\w+)/)
    const role = match ? roleLabels[match[1]] || match[1] : ''
    return role || raw
  }
  const parsed = raw.trim().startsWith('{') ? tryParseJson(raw) : null
  const text = parsed ? formatJsonDetail(parsed) : raw
  return text.length > 96 ? `${text.slice(0, 96)}...` : text
}

function toLocalSecondString(date) {
  const d = new Date(date)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function buildRangeParams(startValue, endValue) {
  if (!startValue && !endValue) return null
  const start = startValue ? toLocalDate(startValue) : null
  const end = endValue ? toLocalDate(endValue) : null
  if (start) {
    start.setHours(0, 0, 0, 0)
  }
  if (end) {
    end.setHours(23, 59, 59, 999)
  }
  return {
    ...(start ? { start_date: toLocalSecondString(start) } : {}),
    ...(end ? { end_date: toLocalSecondString(end) } : {}),
  }
}

function toLocalDate(value) {
  if (value instanceof Date) return new Date(value)
  const [year, month, day] = String(value).split('-').map(Number)
  if (year && month && day) return new Date(year, month - 1, day)
  return new Date(value)
}

function resetFilters() {
  filter.category = 'all'
  filter.action = ''
  filter.keyword = ''
  startDate.value = null
  endDate.value = null
  page.value = 1
  loadLogs()
}

async function load() {
  page.value = 1
  await loadLogs()
}

async function loadLogs() {
  loading.value = true
  expandedId.value = null
  try {
    const params = { page: page.value, page_size: pageSize }
    if (filter.category !== 'all') params.category = filter.category
    if (filter.action) params.action = filter.action
    if (filter.keyword.trim()) params.keyword = filter.keyword.trim()
    const rangeParams = buildRangeParams(startDate.value, endDate.value)
    if (rangeParams) Object.assign(params, rangeParams)

    const res = await getAuditLogs(params)
    logs.value = res.items || res
    total.value = res.total ?? logs.value.length
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.audit-page {
  min-height: 100%;
}

.audit-header {
  align-items: flex-end;
}

.page-title {
  font-family: var(--font-sans);
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0;
  color: var(--color-text-primary);
}

.page-desc {
  font-size: 13px;
  color: var(--color-text-muted);
  margin-top: 2px;
}

.category-tabs {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
  margin: 0 0 14px;
}

.category-tab {
  min-height: 64px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: var(--color-bg-card);
  color: var(--color-text-secondary);
  text-align: left;
  cursor: pointer;
  transition: border-color 160ms ease, background 160ms ease, color 160ms ease, box-shadow 160ms ease;
}

.category-tab:hover {
  border-color: var(--color-primary);
  background: var(--color-bg-hover);
}

.category-tab.active {
  border-color: rgba(109, 40, 217, 0.34);
  background: var(--sidebar-item-active-bg);
  color: var(--sidebar-text-active);
  box-shadow: 0 1px 0 rgba(109, 40, 217, 0.08);
}

.tab-label {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-primary);
}

.category-tab.active .tab-label {
  color: var(--sidebar-text-active);
}

.tab-desc {
  display: block;
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.35;
  color: var(--color-text-muted);
}

.filter-bar {
  display: grid;
  grid-template-columns: minmax(180px, 0.75fr) minmax(300px, 1.2fr) minmax(360px, 1.2fr) 96px 96px;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}

.filter-action,
.filter-keyword,
.filter-date-group {
  width: 100%;
  min-width: 0;
}

.filter-date-group {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 28px minmax(0, 1fr);
  align-items: center;
  gap: 8px;
  height: 38px;
}

.filter-date-input {
  width: 100%;
  max-width: none;
  min-width: 0;
  --el-input-height: 38px;
}

.date-separator {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 38px;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
}

.filter-date-group :deep(.el-date-editor.el-input),
.filter-date-group :deep(.el-date-editor.el-input__wrapper) {
  width: 100%;
  max-width: none;
}

.filter-action :deep(.ds-trigger),
.filter-keyword :deep(.el-input__wrapper),
.filter-date-input :deep(.el-input__wrapper) {
  height: 38px;
  min-height: 38px;
  border-radius: 7px;
  box-sizing: border-box;
}

.filter-keyword :deep(.el-input__inner),
.filter-date-input :deep(.el-input__inner) {
  height: 36px;
  line-height: 36px;
  font-size: 12px;
}

.filter-date-input :deep(.el-input__prefix),
.filter-date-input :deep(.el-input__suffix) {
  height: 36px;
  display: flex;
  align-items: center;
}

.filter-action :deep(.ds-trigger) {
  padding: 0 12px;
}

.filter-keyword :deep(.el-input__wrapper),
.filter-date-input :deep(.el-input__wrapper) {
  box-shadow: 0 0 0 1px var(--color-border) inset;
}

.filter-keyword :deep(.el-input__wrapper:hover),
.filter-date-input :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--color-border-hover) inset;
}

.filter-keyword :deep(.el-input__wrapper.is-focus),
.filter-date-input :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--color-primary) inset;
}

.filter-btn {
  height: 38px;
  width: 100%;
  padding: 0 14px;
  border: 1px solid var(--color-border);
  border-radius: 7px;
  background: var(--color-bg-card);
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 160ms ease, color 160ms ease, border-color 160ms ease;
}

.filter-btn:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}

.filter-btn.primary {
  border-color: var(--color-primary);
  background: var(--color-primary);
  color: #fff;
}

.audit-panel {
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  overflow: hidden;
}

.audit-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}

.col-time { width: 13%; }
.col-category { width: 11%; }
.col-action { width: 18%; }
.col-user { width: 11%; }
.col-target { width: 12%; }
.col-detail { width: 24%; }
.col-ip { width: 11%; }

.audit-table th {
  padding: 10px 12px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-muted);
  border-bottom: 1px solid var(--color-border-light);
  text-align: left;
  background: var(--color-bg-tertiary);
}

.audit-table td {
  padding: 12px;
  font-size: 13px;
  border-bottom: 1px solid var(--color-border-light);
  vertical-align: middle;
}

.audit-table tr:last-child td {
  border-bottom: none;
}

.audit-row:hover td {
  background: var(--color-bg-hover);
}

.audit-row.expandable {
  cursor: pointer;
}

.audit-row.expanded {
  background: var(--color-bg-secondary);
}

.cell-time {
  font-size: 12px;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  white-space: nowrap;
}

.cell-primary,
.cell-target {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: bottom;
  white-space: nowrap;
}

.cell-primary {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.cell-target {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.cell-detail {
  display: block;
  font-size: 12px;
  line-height: 1.45;
  color: var(--color-text-muted);
  word-break: break-word;
}

.cell-code {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
  font-family: var(--font-mono);
  background: var(--color-bg-secondary);
  padding: 2px 8px;
  border-radius: 5px;
  color: var(--color-text-muted);
}

.category-pill,
.action-badge {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  overflow: hidden;
  white-space: nowrap;
}

.category-pill {
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 600;
  background: var(--color-bg-secondary);
  color: var(--color-text-secondary);
}

.cat-auth { background: rgba(124, 58, 237, 0.08); color: #7c3aed; }
.cat-config { background: rgba(217, 119, 6, 0.08); color: var(--color-warning); }
.cat-billing { background: rgba(5, 150, 105, 0.08); color: var(--color-success); }
.cat-platform { background: rgba(37, 99, 235, 0.08); color: var(--color-primary); }

.action-badge {
  gap: 6px;
  padding: 3px 9px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 500;
  color: var(--color-primary);
  background: rgba(37, 99, 235, 0.08);
  vertical-align: bottom;
}

.action-label {
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}

.badge-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
  background: currentColor;
}

.badge-blue { color: var(--color-primary); background: rgba(37, 99, 235, 0.08); }
.badge-violet { color: #7c3aed; background: rgba(124, 58, 237, 0.08); }
.badge-green { color: var(--color-success); background: rgba(5, 150, 105, 0.08); }
.badge-amber { color: var(--color-warning); background: rgba(217, 119, 6, 0.08); }
.badge-rose { color: var(--color-danger); background: rgba(220, 38, 38, 0.08); }

.detail-summary {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.change-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  max-width: 100%;
  padding: 1px 7px;
  border-radius: 4px;
  font-size: 11.5px;
  background: var(--color-bg-secondary);
  color: var(--color-text-secondary);
}

.change-label {
  font-weight: 600;
  color: var(--color-text-primary);
}

.change-arrow {
  color: var(--color-text-muted);
  font-size: 10px;
}

.change-val-new {
  color: var(--color-primary);
  font-weight: 500;
}

.more-hint {
  font-size: 11px;
  color: var(--color-primary);
  font-weight: 500;
}

.detail-expanded {
  margin-top: 8px;
  padding: 4px 0 2px;
}

.tl-item {
  display: flex;
  align-items: stretch;
  min-height: 28px;
}

.tl-dot-col {
  width: 16px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  position: relative;
  padding-top: 7px;
}

.tl-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
  background: var(--color-primary);
  z-index: 1;
}

.tl-line {
  width: 1.5px;
  flex: 1;
  background: var(--color-border-light);
  margin-top: 2px;
}

.tl-body {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  flex-wrap: wrap;
}

.tl-label {
  font-weight: 600;
  color: var(--color-text-primary);
  min-width: 64px;
}

.tl-arrow {
  color: var(--color-text-muted);
  font-size: 10px;
}

.tl-val-new {
  color: var(--color-primary);
  font-weight: 500;
}

.pagination-wrap {
  padding: 10px 14px;
  display: flex;
  justify-content: flex-end;
  border-top: 1px solid var(--color-border-light);
}

.table-empty {
  text-align: center;
  padding: 42px 16px !important;
  color: var(--color-text-muted);
  font-size: 13px;
}

@media (max-width: 1180px) {
  .category-tabs {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .audit-table {
    min-width: 1180px;
  }

  .audit-panel {
    overflow-x: auto;
  }
}

@media (max-width: 760px) {
  .category-tabs {
    grid-template-columns: 1fr;
  }

  .filter-bar {
    grid-template-columns: 1fr 1fr;
  }

  .filter-action,
  .filter-keyword,
  .filter-date-group {
    grid-column: 1 / -1;
  }
}
</style>
