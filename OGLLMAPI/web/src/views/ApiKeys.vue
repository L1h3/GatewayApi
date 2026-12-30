<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>API 密钥</h2>
        <p class="page-desc">管理 API Key 的创建、权限与用量</p>
      </div>
      <div class="header-actions">
        <button class="btn-action" @click="showInactive = !showInactive">
          {{ showInactive ? '隐藏已禁用' : '显示已禁用' }}
        </button>
        <button v-if="userStore.canCreateKey" class="ak-primary-btn" @click="showAdd">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          创建密钥
        </button>
      </div>
    </div>

    <div class="table-card">
      <TableSkeleton v-if="loading" :rows="6" :columns="[2.2, 1.2, 1.6, 1.2, 1.6]" />
      <div v-else>
        <table class="data-table api-keys-table">
          <colgroup>
            <col class="ak-col-name" />
            <col class="ak-col-owner" />
            <col class="ak-col-quota" />
            <col class="ak-col-last-used" />
            <col class="ak-col-actions" />
          </colgroup>
          <thead>
            <tr>
              <th>名称</th>
              <th>归属</th>
              <th class="center" title="当前 API Key 的累计消费金额 / 单独消费上限，不等同于组织余额">已用 / 限额(元)</th>
              <th>最后使用</th>
              <th class="actions-col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in pagedKeys" :key="row.id" class="data-row" :class="{ 'row-disabled': !row.is_active }">
              <!-- 名称 -->
              <td>
                <div class="key-name-row">
                  <template v-if="renamingId === row.id">
                    <input class="rename-input" v-model="renameInput" @keyup.enter="submitRename(row)" @keyup.esc="renamingId = ''" @blur="submitRename(row)" autofocus />
                  </template>
                  <template v-else>
                    <span class="key-name" :title="row.name || '未命名'">{{ row.name || '未命名' }}</span>
                    <span v-if="row.invalid_reason === 'user_deleted'" class="key-status-badge disabled">已失效</span>
                    <span v-else-if="!row.is_active" class="key-status-badge disabled">已禁用</span>
                    <button v-if="canManageKeys" class="icon-action" title="重命名" @click="startRename(row)">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                    </button>
                  </template>
                </div>
              </td>
              <!-- 标签 -->
              <td>
                <div class="key-tags-cell">
                  <span v-if="userStore.isAdmin && row.username" class="key-user-tag" :title="row.username">
                    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin-right:3px"><path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
                    {{ row.username }}
                  </span>
                  <span v-else class="cell-muted">当前用户</span>
                </div>
              </td>
              <td class="center">
                <div class="quota-cell">
                  <div class="quota-bar">
                    <div class="quota-bar-fill" :style="{
                      width: quotaUsagePercent(row) + '%',
                      background: quotaUsageColor(row)
                    }"></div>
                  </div>
                  <span class="quota-text" :title="quotaCellTitle(row)">
                    <span class="quota-used">¥{{ formatMoney(row.used_amount) }}</span>
                    <span class="quota-sep">/</span>
                    <span class="quota-limit">{{ formatQuotaLimit(row.quota) }}</span>
                  </span>
                </div>
              </td>
              <td>
                <span class="cell-muted" style="font-size:12px">
                  {{ row.last_used_at ? formatServerDateTime(row.last_used_at) : '从未使用' }}
                </span>
              </td>
              <td class="actions-cell">
                <div class="row-actions">
                  <button class="btn-action" @click="showKey(row)">密钥</button>
                  <button class="btn-action" @click="showStats(row)">统计</button>
                  <template v-if="canManageKeys">
                    <button v-if="canEditKeySettings" class="btn-action" @click="showSettings(row)">设置</button>
                    <button v-if="row.is_active" class="btn-action danger" @click="handleToggle(row)">禁用</button>
                    <button v-else-if="row.invalid_reason !== 'user_deleted'" class="btn-action success" @click="handleToggle(row)">启用</button>
                    <button class="btn-action danger" @click="handleDelete(row)">删除</button>
                  </template>
                </div>
              </td>
            </tr>
            <tr v-if="!visibleKeys.length && !loading">
              <td colspan="5" class="table-empty">暂无密钥，点击右上角创建</td>
            </tr>
          </tbody>
        </table>
        <div v-if="visibleKeys.length > pageSize" class="ak-page-nav">
          <el-pagination
            v-model:current-page="page"
            :page-size="pageSize"
            :total="visibleKeys.length"
            :pager-count="7"
            layout="total, prev, pager, next"
            small
          />
        </div>
      </div>
    </div>

    <!-- Create Key Dialog -->
    <el-dialog v-model="addVisible" title="创建 API 密钥" width="450px" destroy-on-close>
      <el-form :model="form" label-position="top">
        <el-form-item v-if="userStore.isAdmin" label="分配对象">
          <DarkSelect v-model="form.target_user_id" :options="assignableUserOptions" placeholder="当前登录用户" style="width:100%" />
          <div class="form-hint">可直接分配给“未配置密钥”的用户；留空则为当前登录用户创建。</div>
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="form.name" placeholder="便于识别的名称，如: 生产环境" />
        </el-form-item>
        <div v-if="canEditKeySettings" style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
          <el-form-item label="每分钟请求上限">
            <el-input-number v-model="form.rate_limit" :min="1" :max="10000" style="width:100%" />
            <div class="form-hint">该密钥每分钟最多请求次数；默认 20 次/分钟，仍受组织限流约束。</div>
          </el-form-item>
          <el-form-item label="单 Key 消费限额 (¥)">
            <el-input-number v-model="form.quota" :min="-1" :precision="2" style="width:100%" />
            <div class="form-hint">此密钥可消费的最大金额；-1 表示不单独限制，仍受账户余额控制。</div>
          </el-form-item>
        </div>
        <el-form-item label="IP 白名单">
          <div class="ip-tags-wrap">
            <el-tag v-for="(ip, idx) in form.allowed_ips" :key="ip" closable size="small"
              @close="form.allowed_ips.splice(idx, 1)" style="margin:0 4px 4px 0">{{ ip }}</el-tag>
          </div>
          <el-input v-model="ipInput" placeholder="输入 IP 后按回车添加，留空不限制" style="width:100%"
            @keyup.enter="addIp" />
          <div class="form-hint">支持 IPv4/IPv6，留空则不限制来源 IP</div>
        </el-form-item>
        <label class="policy-confirm">
          <input v-model="acceptedApiPolicy" type="checkbox" />
          <span>
            我确认密钥使用者将遵守
            <RouterLink to="/terms" target="_blank">用户服务协议中的 API 使用规范和 AI 生成内容标识要求</RouterLink>
          </span>
        </label>
      </el-form>
      <template #footer>
        <button class="btn-action" @click="addVisible = false">取消</button>
        <button class="ak-primary-btn" @click="handleAdd" :disabled="saving || !acceptedApiPolicy">{{ saving ? '创建中...' : '创建' }}</button>
      </template>
    </el-dialog>

    <!-- Key Preview Dialog -->
    <el-dialog v-model="keyVisible" title="查看 API 密钥" width="560px" destroy-on-close>
      <div v-if="keyRow" class="key-preview">
        <div class="key-preview-meta">
          <span class="key-preview-name">{{ keyRow.name || '未命名' }}</span>
          <span v-if="keyRow.username" class="key-user-tag">{{ keyRow.username }}</span>
        </div>
        <div class="key-preview-box">
          <code>{{ keyRow.key }}</code>
          <button class="btn-action" @click="copyKey(keyRow.key)">复制</button>
        </div>
        <div class="key-preview-note">密钥仅在需要分发或排查调用时查看，请避免在截图和聊天中暴露完整内容。</div>
      </div>
      <template #footer>
        <button class="ak-primary-btn" @click="keyVisible = false">关闭</button>
      </template>
    </el-dialog>

    <!-- Key Settings Dialog -->
    <el-dialog v-model="settingsVisible" title="密钥设置" width="430px" destroy-on-close>
      <el-form :model="settingsForm" label-position="top">
        <el-form-item label="每分钟请求上限">
          <el-input-number v-model="settingsForm.rate_limit" :min="1" :max="10000" style="width:100%" />
          <div class="form-hint">只影响当前 API Key。组织总请求上限在「组织管理」调整；新建密钥默认值在「系统设置」的默认 RPM 调整。</div>
        </el-form-item>
        <el-form-item label="单 Key 消费限额 (¥)">
          <el-input-number v-model="settingsForm.quota" :min="-1" :precision="2" style="width:100%" />
          <div class="form-hint">-1 表示不单独限制，仍受组织余额、组织额度和计费策略控制。</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="btn-action" @click="settingsVisible = false">取消</button>
        <button class="ak-primary-btn" @click="handleSettingsSave" :disabled="settingsSaving">
          {{ settingsSaving ? '保存中...' : '保存' }}
        </button>
      </template>
    </el-dialog>

    <!-- Key Stats Drawer -->
    <el-drawer v-model="statsVisible" :title="statsKey ? (statsKey.name || '未命名') + ' - 统计详情' : '统计详情'" size="540px" direction="rtl" class="ak-stats-drawer">
      <div>
        <el-skeleton v-if="statsLoading" :rows="6" animated />
        <template v-else-if="stats">
          <div class="stats-focus-grid">
            <div class="stats-focus-card is-cost-card">
              <span class="stats-focus-label">花费</span>
              <strong class="stats-focus-value is-cost">{{ formatStatsMoney(stats.total_cost) }}</strong>
              <span class="stats-focus-sub">累计消费 · 今日 {{ formatStatsMoney(stats.today_cost) }}</span>
            </div>
            <div class="stats-focus-card is-request-card">
              <span class="stats-focus-label">调用</span>
              <strong class="stats-focus-value">{{ formatNumber(stats.total_requests) }}</strong>
              <span class="stats-focus-sub">累计请求 · 今日 {{ formatNumber(stats.today_requests) }} 次</span>
            </div>
            <div class="stats-focus-card" :class="'is-' + statsHealthLevel">
              <span class="stats-focus-label">健康</span>
              <strong class="stats-focus-value">{{ statsHealthText }}</strong>
              <span class="stats-focus-sub">{{ statsHealthMeta }}</span>
            </div>
            <div class="stats-focus-card" :class="'is-' + quotaStatusLevel">
              <span class="stats-focus-label">额度</span>
              <strong class="stats-focus-value">{{ quotaCardText }}</strong>
              <span class="stats-focus-sub">{{ quotaCardMeta }}</span>
            </div>
          </div>

          <div class="stats-section">
            <div class="stats-section-title">花费 · 全部时间计费构成</div>
            <div v-if="activeBillingBreakdown.length" class="billing-breakdown-list">
              <div v-for="item in activeBillingBreakdown" :key="item.unit" class="billing-breakdown-item">
                <div class="billing-breakdown-main">
                  <div class="billing-breakdown-head">
                    <span class="billing-unit-label">{{ item.label }}</span>
                  </div>
                  <div class="billing-breakdown-meta">
                    <span>{{ billingUnitUsageText(item) }}</span>
                  </div>
                  <div class="billing-meter"><span :style="{ width: billingShareWidth(item) }"></span></div>
                </div>
                <div class="billing-breakdown-stats">
                  <div class="billing-stat">
                    <span>金额</span>
                    <strong>{{ formatStatsMoney(item.charge) }}</strong>
                  </div>
                  <div class="billing-stat">
                    <span>请求</span>
                    <strong>{{ formatNumber(item.records) }} 条</strong>
                  </div>
                  <div class="billing-stat">
                    <span>占比</span>
                    <strong>{{ Number(item.share || 0).toFixed(1) }}%</strong>
                  </div>
                </div>
              </div>
            </div>
            <div v-else class="stats-empty">暂无计费记录</div>
          </div>

          <div class="stats-section">
            <div class="stats-section-title">调用 · 使用概况</div>
            <div class="stats-row"><span class="stats-label">累计请求</span><span class="stats-value">{{ formatNumber(stats.total_requests) }}</span></div>
            <div class="stats-row"><span class="stats-label">今日请求</span><span class="stats-value">{{ formatNumber(stats.today_requests) }}</span></div>
            <div class="stats-row"><span class="stats-label">本月请求</span><span class="stats-value">{{ formatNumber(stats.month_requests) }}</span></div>
            <div class="stats-row">
              <span class="stats-label">最后使用时间</span>
              <span class="stats-value is-time">
                {{ stats.last_used_at ? formatServerDateTime(stats.last_used_at) : '从未使用' }}
              </span>
            </div>
          </div>

          <div class="stats-section">
            <div class="stats-section-title">健康 · 运行概况</div>
            <div class="stats-insight" :class="'is-' + statsHealthLevel">
              {{ statsInsightText }}
            </div>
            <div class="stats-row"><span class="stats-label">累计成功率</span><span class="stats-value">{{ totalSuccessRateText }}</span></div>
            <div class="stats-row"><span class="stats-label">累计失败请求</span><span class="stats-value">{{ formatNumber(stats.total_failed_requests) }}</span></div>
            <div class="stats-row"><span class="stats-label">累计平均延迟</span><span class="stats-value">{{ formatLatency(stats.total_avg_latency_ms) }}</span></div>
          </div>

          <div class="stats-section" style="border-bottom:none">
            <div class="stats-section-title">额度 · 密钥策略</div>
            <div class="quota-progress-section">
              <div class="quota-progress-top">
                <div>
                  <div class="quota-progress-title">额度状态</div>
                  <div class="quota-progress-sub">{{ quotaStatusHint }}</div>
                </div>
                <span class="quota-status-pill" :class="'is-' + quotaStatusLevel">{{ quotaStatusText }}</span>
              </div>
              <div class="progress-bar" style="height:6px; border-radius:3px">
                <div class="fill" :style="{
                  width: (stats.quota < 0 ? 0 : quotaPercent) + '%',
                  background: quotaStatusLevel === 'danger' ? '#d97706' : quotaStatusLevel === 'warning' ? '#f59e0b' : 'var(--color-primary)'
                }"></div>
              </div>
            </div>
            <div class="stats-row"><span class="stats-label">请求限速</span><span class="stats-value">{{ formatNumber(statsKey?.rate_limit) }} RPM</span></div>
            <div class="stats-row"><span class="stats-label">单 Key 限额</span><span class="stats-value">{{ formatQuotaLimit(stats.quota) }}</span></div>
          </div>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getKeys, createKey, deleteKey, getKeyStats, batchKeyAction, renameKey, updateKeySettings, getUsers, createKeyForUser } from '../api'
import { useUserStore } from '../stores/user'
import DarkSelect from '../components/DarkSelect.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'

const userStore = useUserStore()
// 组织普通用户不能管理密钥（由管理员分发管理）
const canManageKeys = computed(() => userStore.isAdmin || !userStore.user?.org_id)
const canEditKeySettings = computed(() => userStore.isAdmin)
const keys = ref([])
const showInactive = ref(false)
const loading = ref(false)
const page = ref(1)
const pageSize = 20
const renamingId = ref('')
const renameInput = ref('')
const keyVisible = ref(false)
const keyRow = ref(null)
const settingsVisible = ref(false)
const settingsSaving = ref(false)
const settingsKey = ref(null)
const settingsForm = reactive({ rate_limit: 20, quota: -1 })

async function startRename(row) {
  renamingId.value = row.id
  renameInput.value = row.name
}

async function submitRename(row) {
  if (!renameInput.value.trim()) return
  try {
    await renameKey(row.id, renameInput.value.trim())
    row.name = renameInput.value.trim()
    ElMessage.success('已重命名')
  } finally {
    renamingId.value = ''
  }
}

const addVisible = ref(false)
const saving = ref(false)
const form = reactive({ name: '', rate_limit: 20, quota: -1, allowed_ips: [], target_user_id: '' })
const ipInput = ref('')
const assignableUsers = ref([])
const acceptedApiPolicy = ref(false)

function addIp() {
  const val = ipInput.value.trim()
  if (val && !form.allowed_ips.includes(val)) {
    form.allowed_ips.push(val)
  }
  ipInput.value = ''
}

// Stats drawer
const statsVisible = ref(false)
const statsLoading = ref(false)
const statsKey = ref(null)
const stats = ref(null)
const quotaPercent = computed(() => {
  const quota = Number(stats.value?.quota ?? -1)
  if (!stats.value || quota < 0) return 0
  if (quota === 0) return 100
  return Math.min(100, Math.round(Number(stats.value.used_amount || 0) / quota * 100))
})
const quotaStatusLevel = computed(() => {
  const quota = Number(stats.value?.quota ?? -1)
  if (quota < 0) return 'ok'
  if (quotaPercent.value >= 90) return 'danger'
  if (quotaPercent.value >= 70) return 'warning'
  return 'ok'
})
const quotaStatusText = computed(() => {
  const quota = Number(stats.value?.quota ?? -1)
  if (quota < 0) return '无限额'
  if (quotaStatusLevel.value === 'danger') return '接近上限'
  if (quotaStatusLevel.value === 'warning') return '偏高'
  return '正常'
})
const quotaCardText = computed(() => {
  const quota = Number(stats.value?.quota ?? -1)
  if (quota < 0) return '无限额'
  return `${quotaPercent.value}%`
})
const quotaCardMeta = computed(() => {
  const quota = Number(stats.value?.quota ?? -1)
  const used = Number(stats.value?.used_amount || 0)
  if (quota < 0) return '无单 Key 限额'
  return `${quotaStatusText.value} · 剩余 ${formatStatsMoney(Math.max(quota - used, 0))}`
})
const quotaStatusHint = computed(() => {
  const quota = Number(stats.value?.quota ?? -1)
  const used = Number(stats.value?.used_amount || 0)
  if (quota < 0) return `已消费 ${formatStatsMoney(used)}，仍受账户余额和组织策略约束`
  const remaining = Math.max(quota - used, 0)
  return `已用 ${formatStatsMoney(used)} / ${formatStatsMoney(quota)}，剩余 ${formatStatsMoney(remaining)}`
})
const statsHealthLevel = computed(() => {
  const totalRequests = Number(stats.value?.total_requests ?? 0)
  const failed = Number(stats.value?.total_failed_requests ?? 0)
  const running = Number(stats.value?.total_running_requests ?? 0)
  if (totalRequests === 0) return 'idle'
  if (failed > 0) return 'warning'
  if (running > 0) return 'pending'
  return 'ok'
})
const statsHealthText = computed(() => {
  const totalRequests = Number(stats.value?.total_requests ?? 0)
  const failed = Number(stats.value?.total_failed_requests ?? 0)
  const running = Number(stats.value?.total_running_requests ?? 0)
  if (totalRequests === 0) return '暂无调用'
  if (failed > 0) return `${formatNumber(failed)} 次失败`
  if (running > 0) return `${formatNumber(running)} 条进行中`
  return '正常'
})
const totalSuccessRateText = computed(() => (
  Number(stats.value?.total_requests ?? 0) > 0 ? formatPercent(stats.value?.total_success_rate) : '--'
))
const statsHealthMeta = computed(() => {
  if (Number(stats.value?.total_requests ?? 0) === 0) {
    return '还没有历史调用'
  }
  return `累计成功率 ${totalSuccessRateText.value} · 均延迟 ${formatLatency(stats.value?.total_avg_latency_ms)}`
})
const statsInsightText = computed(() => {
  if (Number(stats.value?.total_requests ?? 0) === 0) {
    return '这把 Key 还没有历史调用记录，后续可从累计调用、失败和计费构成判断使用情况。'
  }
  const failed = Number(stats.value?.total_failed_requests ?? 0)
  if (failed > 0) return `历史调用中有 ${formatNumber(failed)} 次失败，请优先查看使用记录中的失败日志和模型错误。`
  if (quotaStatusLevel.value !== 'ok') return '额度使用偏高，继续高频调用前建议先提高限额或充值。'
  return '历史调用没有异常失败，重点关注累计消费增长和额度剩余即可。'
})
const totalBillingItems = computed(() => filterBillingBreakdown(stats.value?.billing_breakdown))
const activeBillingBreakdown = computed(() => totalBillingItems.value)
const visibleKeys = computed(() => showInactive.value ? keys.value : keys.value.filter(k => k.is_active))
const totalPages = computed(() => Math.ceil(visibleKeys.value.length / pageSize) || 1)
const pagedKeys = computed(() => {
  const start = (page.value - 1) * pageSize
  return visibleKeys.value.slice(start, start + pageSize)
})

watch(showInactive, () => {
  page.value = 1
})

watch(totalPages, nextTotalPages => {
  if (page.value > nextTotalPages) page.value = nextTotalPages
})

function formatMoney(value) {
  return Number(value || 0).toFixed(2)
}

function formatStatsMoney(value) {
  return `¥${Number(value || 0).toFixed(4)}`
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString()
}

function formatPercent(value) {
  return `${Number(value || 0).toFixed(1)}%`
}

function formatLatency(value) {
  const latency = Number(value || 0)
  return latency > 0 ? `${latency.toLocaleString()}ms` : '--'
}

function formatQuotaLimit(value) {
  return Number(value) < 0 ? '无限额' : `¥${formatMoney(value)}`
}

function filterBillingBreakdown(items) {
  if (!Array.isArray(items)) return []
  return items.filter(item => (
    Number(item.records || 0) > 0 ||
    Number(item.tokens || 0) > 0 ||
    Number(item.billed_requests || 0) > 0 ||
    Number(item.billed_seconds || 0) > 0 ||
    Number(item.charge || 0) > 0
  ))
}

function billingUnitUsageText(item) {
  if (item.unit === 'request') {
    return `${formatNumber(item.billed_requests || item.records)} 次计费`
  }
  if (item.unit === 'second') {
    return `${formatNumber(item.billed_seconds)} 秒计费`
  }
  return `${formatNumber(item.tokens)} Token`
}

function billingShareWidth(item) {
  return `${Math.max(0, Math.min(100, Number(item.share || 0)))}%`
}

function quotaUsagePercent(row) {
  const quota = Number(row.quota || 0)
  if (quota < 0) return 0
  if (quota === 0) return 100
  return Math.min((Number(row.used_amount || 0) / quota) * 100, 100)
}

function quotaUsageColor(row) {
  const percent = quotaUsagePercent(row)
  if (percent >= 90) return 'var(--color-danger)'
  if (percent >= 70) return 'var(--color-warning)'
  return 'var(--color-primary)'
}

function quotaCellTitle(row) {
  const used = `已消费 ¥${formatMoney(row.used_amount)}`
  const limit = Number(row.quota) < 0
    ? '无单独消费限额，仍受账户余额和组织策略约束'
    : `单 Key 消费限额 ¥${formatMoney(row.quota)}`
  return `${used}；${limit}`
}

function copyKey(key) {
  navigator.clipboard.writeText(key)
  ElMessage.success('已复制到剪贴板')
}

function showKey(row) {
  keyRow.value = row
  keyVisible.value = true
}

function showSettings(row) {
  settingsKey.value = row
  settingsForm.rate_limit = Number(row.rate_limit || 20)
  settingsForm.quota = Number(row.quota ?? -1)
  settingsVisible.value = true
}

async function handleSettingsSave() {
  if (!settingsKey.value) return
  settingsSaving.value = true
  try {
    const res = await updateKeySettings(settingsKey.value.id, {
      rate_limit: settingsForm.rate_limit,
      quota: settingsForm.quota,
    })
    settingsKey.value.rate_limit = res.rate_limit
    settingsKey.value.quota = res.quota
    settingsVisible.value = false
    ElMessage.success('密钥设置已更新')
  } finally {
    settingsSaving.value = false
  }
}

function setCurrentApiKey(key) {
  if (!key) return
  localStorage.setItem('apiKey', key)
}

function findPreferredActiveKey(items) {
  if (!Array.isArray(items)) return null
  const currentUserId = userStore.user?.id
  if (currentUserId) {
    const ownActive = items.find(k => k.is_active && k.user_id === currentUserId)
    if (ownActive) return ownActive
  }
  if (!userStore.isAdmin) return items.find(k => k.is_active) || null
  return null
}

async function load() {
  loading.value = true
  try {
    keys.value = (await getKeys()).map(k => ({ ...k, _show: false }))
    if (userStore.isAdmin) {
      const users = await getUsers()
      assignableUsers.value = users.filter(u => u.is_active && !u.has_active_key && u.role !== 'super_admin')
    } else {
      assignableUsers.value = []
    }
    const currentKey = localStorage.getItem('apiKey')
    const activeKey = findPreferredActiveKey(keys.value)
    const currentStillValid = currentKey && keys.value.some(k => k.is_active && k.key === currentKey)
    if (!currentStillValid && activeKey) {
      setCurrentApiKey(activeKey.key)
    }
  } finally { loading.value = false }
}

function showAdd() {
  Object.assign(form, { name: '', rate_limit: 20, quota: -1, allowed_ips: [], target_user_id: '' })
  acceptedApiPolicy.value = false
  addVisible.value = true
}

const assignableUserOptions = computed(() => [
  { value: '', label: '当前登录用户' },
  ...assignableUsers.value.map(u => ({
    value: u.id,
    label: `${u.username}${u.org_name ? ` · ${u.org_name}` : ''}${u.role === 'org_admin' ? ' · 组织管理员' : ''}`,
  })),
])

async function handleAdd() {
  if (!acceptedApiPolicy.value) {
    return ElMessage.warning('请先确认 API 使用规范和 AI 生成内容标识要求')
  }
  saving.value = true
  try {
    const payload = {
      name: form.name,
      allowed_ips: form.allowed_ips,
    }
    if (canEditKeySettings.value) {
      payload.rate_limit = form.rate_limit
      payload.quota = form.quota
    }
    const res = userStore.isAdmin && form.target_user_id
      ? await createKeyForUser(form.target_user_id, payload)
      : await createKey(payload)
    if (!form.target_user_id || form.target_user_id === userStore.user?.id) {
      setCurrentApiKey(res.key)
    }
    addVisible.value = false
    await load()
    ElMessage.success('密钥创建成功，可在列表中查看与复制')
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '创建失败')
  } finally { saving.value = false }
}

async function handleToggle(row) {
  if (row.invalid_reason === 'user_deleted') {
    ElMessage.warning('该密钥归属用户已删除，当前仅保留历史记录，不能重新启用')
    return
  }
  if (row.is_active) {
    await ElMessageBox.confirm('确定禁用此密钥？禁用后使用该密钥的请求将被拒绝。', '禁用密钥', { type: 'warning' })
    await batchKeyAction('disable', [row.id])
    ElMessage.success('已禁用')
  } else {
    await batchKeyAction('enable', [row.id])
    ElMessage.success('已启用')
  }
  load()
}

async function handleDelete(row) {
  await ElMessageBox.confirm(
    `确定删除密钥“${row.name || '未命名'}”？没有历史调用记录的密钥会被彻底删除；已有历史记录的密钥不能删除，只能禁用。`,
    '删除密钥',
    { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
  )
  try {
    await deleteKey(row.id)
    if (localStorage.getItem('apiKey') === row.key) {
      localStorage.removeItem('apiKey')
    }
    ElMessage.success('已删除')
    load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '删除失败')
  }
}

async function showStats(row) {
  statsKey.value = row
  stats.value = null
  statsVisible.value = true
  statsLoading.value = true
  try {
    stats.value = await getKeyStats(row.id)
  } finally {
    statsLoading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
/* ── ApiKeys — Light Theme ── */

.page { max-width: 1360px; margin: 0 auto; }
.header-actions { display: flex; gap: 10px; align-items: center; }
.table-card { overflow: hidden; }
.api-keys-table {
  width: 100%;
  min-width: 0;
  table-layout: fixed;
}
.api-keys-table .ak-col-name { width: 21%; }
.api-keys-table .ak-col-owner { width: 16%; }
.api-keys-table .ak-col-quota { width: 15%; }
.api-keys-table .ak-col-last-used { width: 18%; }
.api-keys-table .ak-col-actions { width: 30%; }
.api-keys-table th,
.api-keys-table td {
  overflow: hidden;
  text-overflow: ellipsis;
}
.api-keys-table thead th,
.api-keys-table thead th.center,
.api-keys-table thead th.actions-col {
  height: 52px;
  padding-top: 0;
  padding-bottom: 0;
  text-align: center;
  vertical-align: middle;
  line-height: 1.2;
}
.api-keys-table tbody td,
.api-keys-table tbody td.center,
.api-keys-table tbody td.actions-cell {
  text-align: center;
  vertical-align: middle;
}

/* Native checkbox — light theme */
input[type="checkbox"] {
  width: 15px; height: 15px; border-radius: 3px; cursor: pointer;
  accent-color: var(--color-primary);
  -webkit-appearance: auto; appearance: auto;
}

/* Dialog form — tighter spacing */
:deep(.el-dialog) .el-form-item { margin-bottom: 16px; }
:deep(.el-dialog) .el-form-item__label { padding-bottom: 4px; font-size: 13px; }

/* Primary btn */
.ak-primary-btn {
  display: inline-flex; align-items: center; gap: 6px;
  height: 34px; padding: 0 14px; border-radius: 6px; border: none;
  background: var(--color-primary); color: #fff;
  font-size: 13px; font-weight: 600; cursor: pointer; transition: all 0.2s;
}
.ak-primary-btn:hover:not(:disabled) { background: var(--color-primary-dark); }
.ak-primary-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.btn-action.sm { padding: 5px 10px; font-size: 12px; }
.btn-action.success { color: var(--color-success); border-color: var(--color-success); }
.btn-action.success:hover { background: rgba(5,150,105,0.06); }
.actions-col { text-align: center; }
.actions-cell { overflow: visible !important; }
.row-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  flex-wrap: wrap;
  white-space: normal;
}
.row-actions .btn-action {
  min-width: 42px;
  height: 30px;
  justify-content: center;
  padding: 0 8px;
}

/* Disabled row */
.row-disabled { opacity: 0.45; }

/* Status badge */
.key-status-badge {
  display: inline-flex; align-items: center; font-size: 11px; font-weight: 600;
  padding: 1px 6px; border-radius: 4px; line-height: 1.6;
}
.key-status-badge.disabled { color: var(--color-danger); background: rgba(220,38,38,0.08); }

/* Key info cells */
.key-name-row { display: flex; align-items: center; justify-content: center; gap: 8px; min-width: 0; }
.key-tags-cell { display: flex; align-items: center; justify-content: center; gap: 6px; min-width: 0; }
.rename-input {
  background: #fff; border: 1px solid var(--color-primary-light); border-radius: 6px;
  color: var(--color-text-primary); font-size: 13px; padding: 2px 8px; outline: none; width: 160px;
}
.key-name {
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.key-code {
  font-size: 12px; font-family: var(--font-mono);
  color: var(--color-text-secondary); background: var(--color-bg-secondary);
  padding: 3px 8px; border-radius: 4px;
}
/* User tag */
.key-user-tag {
  display: inline-flex; align-items: center; height: 20px;
  max-width: 100%;
  min-width: 0;
  padding: 0 7px; font-size: 11px; font-weight: 600; border-radius: 4px;
  background: rgba(124,58,237,0.08); color: var(--color-primary);
  border: 1px solid rgba(124,58,237,0.15);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.key-user-tag svg {
  flex: 0 0 auto;
}
.key-user-tag {
  max-width: 150px;
}

.ak-page-nav {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-top: 2px;
  padding: 14px 16px 16px;
  border-top: 1px solid var(--color-border-light);
  background: linear-gradient(180deg, rgba(123, 92, 255, 0.03) 0%, rgba(123, 92, 255, 0) 100%);
}

/* Icon action */
.icon-action {
  background: none; border: none; color: var(--color-text-muted); cursor: pointer;
  padding: 3px; border-radius: 4px; display: inline-flex; align-items: center;
  transition: color 0.15s;
}
.icon-action:hover { color: var(--color-text-secondary); }

/* Quota cell with progress bar */
.quota-cell { display: flex; flex-direction: column; gap: 4px; }
.quota-bar { height: 4px; border-radius: 2px; background: var(--color-border-light); overflow: hidden; }
.quota-bar-fill { height: 100%; border-radius: 2px; transition: width 0.4s ease; }
.quota-text {
  font-size: 11.5px; font-family: var(--font-mono);
  display: flex; align-items: center; gap: 2px; justify-content: center;
}
.quota-used { color: var(--color-text-secondary); font-weight: 600; }
.quota-sep { color: var(--color-border); margin: 0 3px; }
.quota-limit { color: var(--color-text-muted); }

/* Form */
.form-hint { font-size: 11px; color: var(--color-text-muted); margin-top: 2px; line-height: 1.3; }
.ip-tags-wrap { display: flex; flex-wrap: wrap; margin-bottom: 6px; }
.policy-confirm {
  display: grid;
  grid-template-columns: 16px 1fr;
  gap: 8px;
  align-items: flex-start;
  margin: 0 0 4px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.65;
}
.policy-confirm input {
  width: 14px;
  height: 14px;
  margin-top: 3px;
  accent-color: var(--color-primary);
}
.policy-confirm a {
  color: var(--color-primary-dark);
  font-weight: 700;
  text-decoration: none;
}
.policy-confirm a:hover { text-decoration: underline; }

.key-preview { display: flex; flex-direction: column; gap: 12px; }
.key-preview-meta { display: flex; align-items: center; gap: 8px; }
.key-preview-name { font-size: 14px; font-weight: 700; color: var(--color-text-primary); }
.key-preview-box {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-hover);
}
.key-preview-box code {
  min-width: 0;
  overflow-wrap: anywhere;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--color-text-primary);
}
.key-preview-note {
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.6;
}

/* Stats drawer */
.stats-focus-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 18px;
}
.stats-focus-card {
  --stats-accent: var(--color-primary);
  --stats-accent-soft: rgba(124, 58, 237, 0.08);
  min-height: 98px;
  padding: 15px 16px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.98), rgba(248, 250, 252, 0.78)),
    radial-gradient(circle at top right, var(--stats-accent-soft), transparent 58%);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.stats-focus-card.is-cost-card {
  --stats-accent: #059669;
  --stats-accent-soft: rgba(5, 150, 105, 0.08);
}
.stats-focus-card.is-request-card {
  --stats-accent: #7c3aed;
  --stats-accent-soft: rgba(124, 58, 237, 0.08);
}
.stats-focus-card.is-warning {
  border-color: rgba(217, 119, 6, 0.28);
  --stats-accent: #d97706;
  --stats-accent-soft: rgba(217, 119, 6, 0.10);
}
.stats-focus-card.is-danger {
  border-color: rgba(194, 65, 12, 0.28);
  --stats-accent: #c2410c;
  --stats-accent-soft: rgba(194, 65, 12, 0.10);
}
.stats-focus-card.is-pending {
  border-color: rgba(124, 58, 237, 0.24);
  --stats-accent: var(--color-primary);
  --stats-accent-soft: rgba(124, 58, 237, 0.10);
}
.stats-focus-card.is-idle {
  --stats-accent: #64748b;
  --stats-accent-soft: rgba(100, 116, 139, 0.08);
}
.stats-focus-label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--stats-accent);
  font-size: 13px;
  font-weight: 800;
}
.stats-focus-label::before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--stats-accent);
  box-shadow: 0 0 0 4px var(--stats-accent-soft);
}
.stats-focus-value {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 22px;
  font-weight: 800;
  line-height: 1.1;
  word-break: break-word;
}
.stats-focus-value.is-cost { color: #059669; }
.stats-focus-card.is-warning .stats-focus-value { color: #b45309; }
.stats-focus-card.is-danger .stats-focus-value { color: #c2410c; }
.stats-focus-card.is-pending .stats-focus-value { color: var(--color-primary); }
.stats-focus-sub {
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.4;
}

.quota-progress-section {
  margin-bottom: 10px;
  padding: 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: #fff;
}
.quota-progress-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.quota-progress-title {
  color: var(--color-text-primary);
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 4px;
}
.quota-progress-sub {
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
}
.quota-status-pill {
  flex: 0 0 auto;
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 12px;
  font-weight: 700;
  background: #ecfdf5;
  color: #047857;
}
.quota-status-pill.is-warning {
  background: #fffbeb;
  color: #b45309;
}
.quota-status-pill.is-danger {
  background: #fff7ed;
  color: #c2410c;
}

.stats-section {
  margin-bottom: 0; padding: 18px 0;
  border-bottom: 1px solid var(--color-border-light);
}
.stats-section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #f8fafc;
  color: var(--color-text-primary);
  font-size: 14px;
  font-weight: 800;
}
.stats-section-title::before {
  content: "";
  width: 4px;
  height: 18px;
  border-radius: 999px;
  background: var(--color-primary);
}
.stats-row { display: flex; align-items: center; justify-content: space-between; padding: 7px 0; }
.stats-label { font-size: 13px; color: var(--color-text-muted); }
.stats-value { font-size: 13px; color: var(--color-text-primary); font-weight: 600; font-family: var(--font-mono); }
.stats-value.is-time {
  font-size: 12px;
  text-align: right;
}
.stats-insight {
  margin-bottom: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f8fafc;
  color: var(--color-text-secondary);
  font-size: 13px;
  line-height: 1.6;
}
.stats-insight.is-warning {
  background: #fffaf0;
  color: #92400e;
}
.stats-insight.is-pending {
  background: #fbf8ff;
  color: var(--color-primary);
}
.stats-insight.is-idle {
  background: #f8fafc;
  color: var(--color-text-secondary);
}
.billing-breakdown-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.billing-breakdown-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(184px, 210px);
  gap: 16px;
  align-items: stretch;
  padding: 14px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: #fff;
}
.billing-breakdown-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
}
.billing-breakdown-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.billing-unit-label {
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 700;
}
.billing-breakdown-meta {
  margin-top: 5px;
  color: var(--color-text-muted);
  font-size: 12px;
}
.billing-meter {
  width: 100%;
  height: 5px;
  margin-top: 10px;
  overflow: hidden;
  border-radius: 999px;
  background: #f1f5f9;
}
.billing-meter span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--color-primary);
}
.billing-breakdown-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  align-items: center;
  gap: 6px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f8fafc;
}
.billing-stat {
  min-width: 0;
  text-align: right;
}
.billing-stat span {
  display: block;
  margin-bottom: 4px;
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1;
}
.billing-stat strong {
  display: block;
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 800;
  line-height: 1.2;
  white-space: nowrap;
}
.billing-stat:first-child strong {
  color: #059669;
}
.billing-stat:last-child strong {
  color: var(--color-primary);
}
.stats-empty {
  padding: 18px 0;
  color: var(--color-text-muted);
  font-size: 13px;
}

/* Drawer light override */
:deep(.el-drawer) { background: #fff !important; border-left: 1px solid var(--color-border); }
:deep(.el-drawer__header) { color: var(--color-text-primary) !important; border-bottom: 1px solid var(--color-border-light); margin-bottom: 0; padding: 20px 24px; }
:deep(.el-drawer__title) { color: var(--color-text-primary) !important; font-weight: 700; }
:deep(.el-drawer__body) { padding: 24px; }

/* Mobile */
@media (max-width: 768px) {
  .table-card { overflow-x: auto; }
  :deep(.el-drawer) { max-width: calc(100vw - 32px) !important; }
  .stats-focus-grid { grid-template-columns: 1fr; }
  .billing-breakdown-item {
    grid-template-columns: 1fr;
  }
  .billing-breakdown-stats {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .billing-stat {
    text-align: left;
  }
}
</style>
