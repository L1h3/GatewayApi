<template>
  <div>
    <div class="page-header">
      <div>
        <h2>{{ t('myInvites.title') }}</h2>
        <p class="page-desc">{{ t('myInvites.subtitle') }}</p>
      </div>
    </div>

    <div v-if="loading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载邀请数据">
      <el-skeleton :rows="4" animated />
      <MetricCardsSkeleton :count="3" />
      <TableSkeleton card :rows="5" :columns="[1.6, 1.2, 1, 1, 1.2]" />
    </div>
    <div v-else>
      <div class="invite-top">
        <div class="content-card invite-card">
          <div class="card-header">
            <h3>{{ t('myInvites.qrTitle') }}</h3>
            <span class="status-pill" :class="codeStatus">{{ codeStatusText }}</span>
          </div>
          <div class="invite-main">
            <div class="poster-frame" :class="{ disabled: codeStatus !== 'active' }">
              <canvas v-if="inviteLink" ref="posterCanvas"></canvas>
              <div v-else class="qr-empty">
                <span class="qr-empty-mark">--</span>
                <span>{{ codeStatus === 'active' ? t('myInvites.noQr') : t('myInvites.qrDisabled') }}</span>
              </div>
            </div>
            <div class="invite-info">
              <div class="invite-code">{{ inviteCode || '-' }}</div>
              <div class="invite-link" :class="{ disabled: !inviteLink }">
                {{ inviteLink || t('myInvites.disabledLink') }}
              </div>
              <div class="invite-actions">
                <button class="btn-action" @click="copyText(inviteCode)" :disabled="codeStatus !== 'active' || !inviteCode">{{ t('myInvites.copyCode') }}</button>
                <button class="btn-action" @click="copyText(inviteLink)" :disabled="!inviteLink">{{ t('myInvites.copyLink') }}</button>
                <button class="btn-action" @click="downloadPoster" :disabled="!inviteLink">{{ t('myInvites.downloadQr') }}</button>
              </div>
              <p v-if="codeStatus === 'active'" class="invite-note">
                {{ t('myInvites.rewardNote', { amount: rewardAmount.toFixed(2) }) }}
              </p>
              <p v-else class="invite-disabled-note">{{ t('myInvites.disabledNote') }}</p>
            </div>
          </div>
        </div>

        <div class="metric-grid">
          <div class="metric-card">
            <div class="metric-label">{{ t('myInvites.metrics.invitedUsers') }}</div>
            <div class="metric-value">{{ stats.invited_count || 0 }}</div>
            <div class="metric-sub">{{ t('myInvites.metrics.invitedUsersSub') }}</div>
          </div>
          <div class="metric-card">
            <div class="metric-label">{{ t('myInvites.metrics.rewards') }}</div>
            <div class="metric-value">&yen;{{ formatMoney(stats.reward_amount) }}</div>
            <div class="metric-sub">{{ t('myInvites.metrics.rewardsSub', { count: stats.reward_count || 0 }) }}</div>
          </div>
          <div class="metric-card">
            <div class="metric-label">{{ t('myInvites.metrics.balance') }}</div>
            <div class="metric-value">&yen;{{ formatMoney(stats.personal_balance) }}</div>
            <div class="metric-sub">{{ t('myInvites.metrics.balanceSub') }}</div>
          </div>
        </div>
      </div>

      <div class="content-card invite-detail-card">
        <div class="card-header">
          <h3>{{ t('myInvites.detailTitle') }}</h3>
          <span class="table-total">{{ t('myInvites.totalPeople', { count: relationsTotal }) }}</span>
        </div>
        <div class="card-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>{{ t('myInvites.columns.user') }}</th>
                <th>{{ t('myInvites.columns.signupTime') }}</th>
                <th>{{ t('myInvites.columns.inviteStatus') }}</th>
                <th>{{ t('myInvites.columns.reward') }}</th>
                <th>{{ t('myInvites.columns.appliedAt') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in relations" :key="row.id" class="data-row">
                <td>
                  <div class="user-cell">
                    <strong>{{ row.invitee_username }}</strong>
                    <span>{{ row.invitee_email }}</span>
                  </div>
                </td>
                <td>{{ formatDate(row.registered_at) }}</td>
                <td><span class="status-pill" :class="row.status">{{ relationStatusText(row.status) }}</span></td>
                <td>
                  <div v-if="row.reward_status" class="reward-cell">
	                    <span class="cell-mono amount">¥{{ formatMoney(row.reward_amount) }}</span>
	                    <span class="status-pill tiny" :class="row.reward_status">{{ rewardStatusText(row.reward_status) }}</span>
	                    <span v-if="row.reward_status === 'pending' && row.reward_release_condition === 'usage_or_recharge'" class="cell-muted">{{ t('myInvites.rewardStatus.waitingActivity') }}</span>
	                  </div>
                  <span v-else class="cell-muted">{{ t('myInvites.rewardStatus.none') }}</span>
                </td>
                <td>{{ formatDate(row.reward_applied_at || row.reward_available_at) }}</td>
              </tr>
              <tr v-if="!relations.length">
                <td colspan="5" class="table-empty">{{ t('myInvites.empty') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { getMyInvitation, getMyInviteRelations } from '../api'
import MetricCardsSkeleton from '../components/MetricCardsSkeleton.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { downloadReferralPoster, REFERRAL_POSTER_TYPES, renderReferralPoster } from '../utils/referral-poster'
import { formatServerDateTime } from '../utils/datetime'

const { t } = useI18n()
const loading = ref(false)
const summary = ref(null)
const relations = ref([])
const relationsTotal = ref(0)
const posterCanvas = ref(null)

const inviteCode = computed(() => summary.value?.code?.invite_code || '')
const codeStatus = computed(() => summary.value?.code?.status || 'inactive')
const inviteLink = computed(() => codeStatus.value === 'active' ? (summary.value?.code?.invite_link || '') : '')
const codeStatusText = computed(() => codeStatus.value === 'active' ? t('myInvites.status.active') : t('myInvites.status.inactive'))
const stats = computed(() => summary.value?.stats || {})
const rewardAmount = computed(() => Number(summary.value?.settings?.reward_amount || 0))

function formatMoney(value) {
  return Number(value || 0).toFixed(2)
}

function formatDate(value) {
  return formatServerDateTime(value) || '-'
}

function relationStatusText(status) {
  const map = {
    valid: 'myInvites.relationStatus.valid',
    invalid: 'myInvites.relationStatus.invalid',
    revoked: 'myInvites.relationStatus.revoked',
  }
  return map[status] ? t(map[status]) : status || '-'
}

function rewardStatusText(status) {
  const map = {
    applied: 'myInvites.rewardStatus.applied',
    pending: 'myInvites.rewardStatus.pending',
    blocked: 'myInvites.rewardStatus.blocked',
    revoked: 'myInvites.rewardStatus.revoked',
  }
  return map[status] ? t(map[status]) : status || '-'
}

const posterOptions = computed(() => ({
  type: REFERRAL_POSTER_TYPES.USER_INVITE,
  link: inviteLink.value,
  code: inviteCode.value,
  rewardAmount: rewardAmount.value,
}))

async function renderPoster() {
  await nextTick()
  if (!posterCanvas.value || !inviteLink.value) return
  await renderReferralPoster(posterCanvas.value, posterOptions.value)
}

async function copyText(text) {
  if (!text) return
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text)
  } else {
    const input = document.createElement('textarea')
    input.value = text
    input.style.position = 'fixed'
    input.style.opacity = '0'
    document.body.appendChild(input)
    input.select()
    document.execCommand('copy')
    document.body.removeChild(input)
  }
  ElMessage.success(t('myInvites.copied'))
}

async function downloadPoster() {
  if (!inviteLink.value) return
  await downloadReferralPoster(posterOptions.value, `${inviteCode.value || 'invite-code'}-poster.png`)
}

async function loadData() {
  loading.value = true
  try {
    const [nextSummary, nextRelations] = await Promise.all([
      getMyInvitation(),
      getMyInviteRelations({ page: 1, page_size: 20 }),
    ])
    summary.value = nextSummary
    relations.value = nextRelations.items || []
    relationsTotal.value = nextRelations.total || 0
    await renderPoster()
  } finally {
    loading.value = false
  }
}

watch(inviteLink, renderPoster)
onMounted(loadData)
</script>

<style scoped>
.invite-top {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(280px, 0.8fr);
  gap: 16px;
  margin-bottom: 16px;
}

.invite-main {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: 24px;
  padding: 22px;
  align-items: center;
}

.poster-frame {
  width: 252px;
  aspect-ratio: 9 / 16;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #fff;
  position: relative;
  overflow: hidden;
}

.poster-frame canvas {
  width: 100%;
  height: 100%;
  display: block;
}

.poster-frame.disabled {
  border-color: #fecaca;
  background: #fffafa;
}

.qr-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  height: 100%;
  padding: 16px;
  box-sizing: border-box;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-muted);
  line-height: 1.5;
}

.poster-frame.disabled .qr-empty {
  color: #b91c1c;
}

.qr-empty-mark {
  font-family: var(--font-mono);
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 0;
  color: currentColor;
  opacity: 0.72;
}

.invite-info {
  min-width: 0;
}

.invite-code {
  font-family: var(--font-mono);
  font-size: 28px;
  font-weight: 800;
  color: var(--color-text-primary);
  letter-spacing: 0;
  margin-bottom: 8px;
}

.invite-link {
  color: var(--color-text-muted);
  font-size: 12px;
  font-family: var(--font-mono);
  word-break: break-all;
  line-height: 1.6;
  margin-bottom: 14px;
}

.invite-link.disabled {
  font-family: var(--font-sans);
  color: #b91c1c;
}

.invite-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.invite-actions :deep(.btn-action:disabled),
.invite-actions .btn-action:disabled {
  opacity: 0.45;
  cursor: not-allowed;
  background: #f8fafc;
  color: var(--color-text-muted);
  border-color: var(--color-border-light);
}

.invite-note {
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.7;
}

.invite-disabled-note {
  display: inline-flex;
  max-width: 520px;
  padding: 8px 10px;
  border: 1px solid #fecaca;
  border-radius: 7px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 12px;
  line-height: 1.6;
}

.metric-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}

.metric-card {
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 18px 20px;
}

.metric-label,
.metric-sub,
.table-total {
  color: var(--color-text-muted);
  font-size: 12px;
}

.metric-value {
  font-family: var(--font-mono);
  font-size: 26px;
  font-weight: 800;
  color: var(--color-text-primary);
  margin: 8px 0 4px;
  letter-spacing: 0;
}

.invite-detail-card .card-body {
  overflow-x: auto;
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

.reward-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.cell-muted {
  color: var(--color-text-muted);
  font-size: 12px;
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

.status-pill.tiny {
  padding: 1px 7px;
  font-size: 11px;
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

.status-pill.pending {
  background: #fff7ed;
  color: #ea580c;
}

@media (max-width: 1080px) {
  .invite-top {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .invite-main {
    grid-template-columns: 1fr;
  }

  .poster-frame {
    width: 100%;
    max-width: 260px;
    margin: 0 auto;
  }
}
</style>
