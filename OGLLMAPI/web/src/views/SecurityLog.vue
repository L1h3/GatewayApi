<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">安全日志</h2>
        <p class="page-desc">查看登录、密码变更等安全相关操作记录</p>
      </div>
      <div style="display:flex; gap:10px; align-items:center">
        <el-date-picker
          v-model="dateRange"
          type="daterange"
          range-separator="至"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          size="small"
          style="width:260px"
          @change="load"
        />
      </div>
    </div>

    <div class="log-card" v-loading="loading">
      <table class="log-table">
        <thead>
          <tr>
            <th class="col-time">时间</th>
            <th class="col-action">操作</th>
            <th class="col-user">用户</th>
            <th class="col-detail">详情</th>
            <th class="col-ip">IP</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in logs" :key="row.id">
            <td><span class="cell-time">{{ formatTime(row.created_at) }}</span></td>
            <td>
              <span class="action-tag" :class="actionClass(row.action)">{{ actionLabel(row.action) }}</span>
            </td>
            <td>
              <span class="cell-user">{{ row.target_name || '-' }}</span>
            </td>
            <td>
              <div class="detail-block">
                <div class="detail-main">{{ detailMain(row.detail) }}</div>
                <div v-if="detailMeta(row.detail).length" class="detail-tags">
                  <span v-for="item in detailMeta(row.detail)" :key="item" class="detail-tag" :title="item">
                    {{ item }}
                  </span>
                </div>
              </div>
            </td>
            <td class="col-ip-cell">
              <code class="cell-ip">{{ row.ip || '-' }}</code>
            </td>
          </tr>
          <tr v-if="!logs.length && !loading">
            <td colspan="5" class="empty-cell">暂无安全日志</td>
          </tr>
        </tbody>
      </table>

      <div v-if="total > pageSize" class="pagination-wrap">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next"
          @current-change="loadLogs"
          small
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getSecurityLogs } from '../api'
import { useUserStore } from '../stores/user'
import { formatServerDateTime } from '../utils/datetime'

const logs = ref([])
const loading = ref(false)
const page = ref(1)
const pageSize = 50
const total = ref(0)
const dateRange = ref(null)
const userStore = useUserStore()

const actionMap = {
  login: '登录',
  change_password: '修改密码',
  reset_password: '重置密码',
}

function actionLabel(a) { return actionMap[a] || a }

function actionClass(a) {
  if (a === 'login') return 'act-login'
  if (a === 'change_password' || a === 'reset_password') return 'act-password'
  return 'act-default'
}

function formatTime(iso) {
  return formatServerDateTime(iso) || ''
}

function splitDetail(detail) {
  if (!detail) return []
  return String(detail)
    .split(/,\s+/)
    .map(s => s.trim())
    .filter(Boolean)
}

function shouldHideDetailPart(part) {
  const normalized = String(part || '').trim()
  if (normalized.startsWith('组织ID:')) return true
  if (!userStore.isSuperAdmin && normalized.startsWith('角色:')) return true
  return false
}

function detailMain(detail) {
  const parts = splitDetail(detail)
  if (!parts.length) return '-'
  const uaIndex = parts.findIndex(p => p.startsWith('UA:'))
  const filtered = uaIndex >= 0 ? parts.filter((_, i) => i !== uaIndex) : parts
  const visible = filtered.filter(p => !shouldHideDetailPart(p))
  return visible[0] || '-'
}

function detailMeta(detail) {
  const parts = splitDetail(detail)
  if (parts.length <= 1) return []
  const main = detailMain(detail)
  return parts
    .filter(p => p !== main && !shouldHideDetailPart(p))
    .map(p => {
      if (p.startsWith('组织名:')) return p
      if (p.startsWith('UA:')) return summarizeUA(p.replace(/^UA:\s*/, ''))
      return p
    })
    .filter(Boolean)
}

function summarizeUA(ua) {
  const raw = String(ua || '')
  const browser =
    /Edg\//i.test(raw) ? 'Edge' :
    /Chrome\//i.test(raw) && !/Edg\//i.test(raw) ? 'Chrome' :
    /Firefox\//i.test(raw) ? 'Firefox' :
    /Safari\//i.test(raw) && !/Chrome\//i.test(raw) ? 'Safari' :
    /WeChat|MicroMessenger/i.test(raw) ? 'WeChat' :
    ''
  const os =
    /Windows/i.test(raw) ? 'Windows' :
    /Mac OS X|Macintosh/i.test(raw) ? 'macOS' :
    /Android/i.test(raw) ? 'Android' :
    /iPhone|iPad|iOS/i.test(raw) ? 'iOS' :
    /Linux/i.test(raw) ? 'Linux' :
    ''
  const parts = [browser, os].filter(Boolean)
  if (parts.length) return `设备: ${parts.join(' / ')}`
  return '设备: 未知'
}

function toLocalSecondString(date) {
  const d = new Date(date)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function buildRangeParams(range) {
  if (!range || !range[0] || !range[1]) return null
  const start = new Date(range[0])
  start.setHours(0, 0, 0, 0)
  const end = new Date(range[1])
  end.setHours(23, 59, 59, 999)
  return {
    start_date: toLocalSecondString(start),
    end_date: toLocalSecondString(end),
  }
}

async function load() {
  page.value = 1
  await loadLogs()
}

async function loadLogs() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    const rangeParams = buildRangeParams(dateRange.value)
    if (rangeParams) {
      Object.assign(params, rangeParams)
    }
    const data = await getSecurityLogs(params)
    logs.value = data
    total.value = data.length >= pageSize ? (page.value + 1) * pageSize : page.value * pageSize
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.log-card {
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 8px; overflow: hidden;
}

.log-table {
  width: 100%; border-collapse: collapse; table-layout: fixed;
}
.col-time { width: 16%; }
.col-action { width: 12%; }
.col-user { width: 16%; }
.col-detail { width: 38%; }
.col-ip { width: 18%; }
.log-table th {
  padding: 10px 16px; font-size: 12px; font-weight: 600;
  color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.03em;
  border-bottom: 1px solid var(--color-border-light); text-align: left;
  background: var(--color-bg-tertiary);
}
.log-table td {
  padding: 10px 16px; font-size: 13px;
  border-bottom: 1px solid var(--color-border-light);
  vertical-align: middle;
}
.log-table tr:last-child td { border-bottom: none; }
.log-table tr:hover td { background: var(--color-bg-hover); }
.col-ip-cell { text-align: left; }

.cell-time {
  font-size: 12px; color: var(--color-text-muted); font-family: var(--font-mono);
  white-space: nowrap;
}
.cell-user { font-size: 13px; font-weight: 500; color: var(--color-text-primary); }
.detail-block { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.detail-main {
  font-size: 12px; color: var(--color-text-primary); font-weight: 500;
  line-height: 1.45; word-break: break-word;
}
.detail-tags {
  display: flex; flex-wrap: wrap; gap: 4px;
}
.detail-tag {
  max-width: 100%;
  font-size: 11px; color: var(--color-text-muted);
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-light);
  border-radius: 999px; padding: 1px 7px;
  line-height: 1.4; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.cell-ip {
  font-size: 11px; font-family: var(--font-mono);
  background: var(--color-bg-secondary); padding: 2px 8px; border-radius: 4px;
  color: var(--color-text-secondary);
  display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis;
}

/* Action tags — compact pills */
.action-tag {
  display: inline-flex; align-items: center; gap: 0;
  padding: 2px 10px; border-radius: 10px;
  font-size: 11px; font-weight: 600; white-space: nowrap;
}
.act-login { background: rgba(124,58,237,0.08); color: var(--color-primary); }
.act-create { background: rgba(5,150,105,0.08); color: var(--color-success); }
.act-delete { background: rgba(220,38,38,0.08); color: var(--color-danger); }
.act-password { background: rgba(217,119,6,0.08); color: var(--color-warning); }
.act-recharge { background: rgba(5,150,105,0.08); color: var(--color-success); }
.act-default { background: var(--color-bg-secondary); color: var(--color-text-secondary); }

.empty-cell { text-align: center; padding: 40px 16px !important; color: var(--color-text-muted); font-size: 13px; }

.pagination-wrap { padding: 10px 16px; display: flex; justify-content: flex-end; border-top: 1px solid var(--color-border-light); }

@media (max-width: 1024px) {
  .col-time { width: 20%; }
  .col-action { width: 14%; }
  .col-user { width: 18%; }
  .col-detail { width: 30%; }
  .col-ip { width: 18%; }
}
</style>
