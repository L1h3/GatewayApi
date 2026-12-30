<template>
  <div>
    <div class="page-header">
      <div>
        <h2>{{ t('payment.title') }}</h2>
        <p class="page-desc">{{ t('payment.subtitle') }}</p>
      </div>
    </div>

    <div class="pay-layout">
      <!-- Recharge Panel -->
      <div class="content-card">
        <div class="card-header">
          <h3>{{ t('payment.onlineTopup') }}</h3>
        </div>
        <div class="card-body-pad">
          <!-- Amount Selection -->
          <div class="section">
            <div class="section-label">{{ t('payment.amount') }}</div>
            <div class="amount-grid">
              <button v-for="a in presetAmounts" :key="a"
                :class="['amount-btn', { active: paymentAmount === a }]"
                @click="selectPresetAmount(a)">
                &yen;{{ a }}
              </button>
            </div>
            <div class="custom-row">
              <label>{{ t('payment.custom') }}</label>
              <input
                class="custom-input"
                type="text"
                inputmode="decimal"
                :value="amountInput"
                :placeholder="t('payment.amountPlaceholder')"
                @input="handleAmountInput"
                @blur="commitAmountInput"
              />
            </div>
          </div>

          <!-- Payment Method -->
          <div class="section">
            <div class="section-label">{{ t('payment.method') }}</div>
            <div class="method-row">
              <button :class="['method-btn', { active: payMethod === 'alipay' }]" @click="payMethod = 'alipay'">
                <img :src="alipayIcon" alt="" class="method-icon method-icon-image" />
                <span>{{ t('payment.method.alipay') }}</span>
              </button>
            </div>
          </div>

          <label class="legal-confirm">
            <input v-model="acceptedBillingTerms" type="checkbox" />
            <span>
              {{ t('payment.legal.prefix') }}
              <RouterLink to="/billing-terms" target="_blank">{{ t('payment.legal.billing') }}</RouterLink>
            </span>
          </label>

          <!-- Pay Button -->
          <button class="pay-btn" @click="handlePay" :disabled="paying || !canPay">
            {{ paying ? t('payment.processing') : t('payment.payNow', { amount: formatPaymentAmount(paymentAmount) }) }}
          </button>

          <!-- QR Code Display -->
          <div v-if="qrUrl" class="qr-section">
            <div class="qr-divider"></div>
            <div class="qr-content">
              <div class="qr-hint">{{ t('payment.qrHint') }}</div>
              <div class="qr-frame">
                <img v-if="qrImageUrl" :src="qrImageUrl" class="qr-img" />
                <div v-else class="qr-loading">{{ t('payment.qrLoading') }}</div>
              </div>
              <div class="qr-order">{{ t('payment.orderNo', { orderNo }) }}</div>
              <div v-if="polling" class="qr-polling">{{ t('payment.polling', { count: pollCount }) }}</div>
              <button class="btn-action" @click="checkStatus" :disabled="checking" style="margin-top:10px">
                {{ t('payment.checkStatus') }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- History Panel -->
      <div class="content-card">
        <div class="card-header">
          <h3>{{ t('payment.records') }}</h3>
        </div>
        <div class="card-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>{{ t('payment.columns.amount') }}</th>
                <th>{{ t('payment.columns.method') }}</th>
                <th>{{ t('payment.columns.status') }}</th>
                <th>{{ t('payment.columns.orderNo') }}</th>
                <th>{{ t('payment.columns.time') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in history" :key="row.order_no" class="data-row">
                <td><span class="cell-mono" style="font-weight:600">&yen;{{ formatPaymentAmount(row.amount) }}</span></td>
                <td>{{ paymentMethodText(row.payment_method) }}</td>
                <td><span class="status-pill" :class="row.status">{{ statusText(row.status) }}</span></td>
                <td><span class="cell-mono" style="font-size:11px; color:var(--color-text-muted)">{{ row.order_no }}</span></td>
                <td><span style="font-size:12px; color:var(--color-text-muted)">{{ formatServerDateTime(row.created_at) }}</span></td>
              </tr>
              <tr v-if="!history.length">
                <td colspan="5" class="table-empty">{{ t('payment.empty') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { createPayment, getPaymentStatus, getPaymentHistory } from '../api'
import QRCode from 'qrcode'
import { useUserStore } from '../stores/user'
import { useRouter } from 'vue-router'
import { formatServerDateTime } from '../utils/datetime'
import alipayIcon from '../assets/alipay-icon.svg'

const userStore = useUserStore()
const router = useRouter()
const { t } = useI18n()

const presetAmounts = [10, 50, 100, 500, 1000]
const amount = ref(10)
const amountInput = ref('10.00')
const payMethod = ref('alipay')
const acceptedBillingTerms = ref(false)
const paying = ref(false)
const checking = ref(false)
const qrUrl = ref('')
const qrImageUrl = ref('')
const orderNo = ref('')
const history = ref([])
const paymentAmount = computed(() => normalizePaymentAmount(amountInput.value))
const canPay = computed(() => paymentAmount.value > 0 && acceptedBillingTerms.value)

watch(qrUrl, async (url) => {
  if (!url) { qrImageUrl.value = ''; return }
  try {
    qrImageUrl.value = await QRCode.toDataURL(url, {
      width: 180, margin: 1,
      color: { dark: '#1a1a1aff', light: '#ffffffff' }
    })
  } catch { qrImageUrl.value = '' }
})
const polling = ref(false)
const pollCount = ref(0)
let pollTimer = null

function statusText(s) {
  return {
    pending: t('payment.status.pending'),
    paid: t('payment.status.paid'),
    failed: t('payment.status.failed'),
    refunded: t('payment.status.refunded'),
  }[s] || s
}

function paymentMethodText(method) {
  return {
    wechat: t('payment.method.wechat'),
    alipay: t('payment.method.alipay'),
    mock: t('payment.method.mock'),
  }[method] || method || '-'
}

function sanitizeAmountText(value) {
  let text = String(value ?? '').replace(/[^\d.]/g, '')
  const dotIndex = text.indexOf('.')
  if (dotIndex >= 0) {
    text = text.slice(0, dotIndex + 1) + text.slice(dotIndex + 1).replace(/\./g, '')
  }

  const hasDecimal = text.includes('.')
  let [integer = '', decimal = ''] = text.split('.')
  integer = integer.replace(/^0+(?=\d)/, '')

  if (!hasDecimal) return integer
  if (!integer) integer = '0'
  return `${integer}.${decimal.slice(0, 2)}`
}

function normalizePaymentAmount(value) {
  const text = sanitizeAmountText(value)
  const numeric = Number(text)
  if (!Number.isFinite(numeric)) return 0
  return Math.round(numeric * 100) / 100
}

function formatPaymentAmount(value) {
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric.toFixed(2) : '0.00'
}

function selectPresetAmount(value) {
  amount.value = value
  amountInput.value = formatPaymentAmount(value)
}

function handleAmountInput(event) {
  const next = sanitizeAmountText(event.target.value)
  event.target.value = next
  amountInput.value = next
  amount.value = normalizePaymentAmount(next)
}

function commitAmountInput() {
  if (!amountInput.value) {
    amount.value = 0
    return
  }
  const next = normalizePaymentAmount(amountInput.value)
  amount.value = next
  amountInput.value = next > 0 ? formatPaymentAmount(next) : ''
}

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
  polling.value = false
  pollCount.value = 0
}

function startPolling() {
  stopPolling()
  polling.value = true
  pollCount.value = 0
  pollTimer = setInterval(async () => {
    pollCount.value++
    if (pollCount.value >= 100) {
      stopPolling()
      ElMessage.warning(t('payment.messages.timeout'))
      return
    }
    try {
      const res = await getPaymentStatus(orderNo.value)
      if (res.status === 'paid') {
        stopPolling()
        ElMessage.success(t('payment.messages.success'))
        qrUrl.value = ''
        loadHistory()
      }
    } catch {}
  }, 3000)
}

async function handlePay() {
  const payableAmount = normalizePaymentAmount(amountInput.value)
  if (!payableAmount || payableAmount <= 0) {
    return ElMessage.warning(t('payment.messages.invalidAmount'))
  }
  if (!acceptedBillingTerms.value) {
    return ElMessage.warning(t('payment.messages.acceptTerms'))
  }
  paying.value = true
  try {
    const res = await createPayment({
      amount: payableAmount,
      payment_method: payMethod.value,
      accepted_billing_terms: true,
      legal_versions: { billing: 'v0.3' },
    })
    orderNo.value = res.order_no
    if (res.pay_type === 'redirect') {
      window.open(res.qr_code_url, '_blank')
      ElMessage.success(t('payment.messages.cashierOpened'))
      loadHistory()
      startPolling()
    } else {
      qrUrl.value = res.qr_code_url
      ElMessage.success(t('payment.messages.orderCreated'))
      loadHistory()
      startPolling()
    }
  } finally { paying.value = false }
}

async function checkStatus() {
  if (!orderNo.value) return
  checking.value = true
  try {
    const res = await getPaymentStatus(orderNo.value)
    if (res.status === 'paid') {
      stopPolling()
      ElMessage.success(t('payment.messages.success'))
      qrUrl.value = ''
      loadHistory()
    } else {
      ElMessage.info(t('payment.messages.currentStatus', { status: statusText(res.status) }))
    }
  } finally { checking.value = false }
}

async function loadHistory() {
  try { history.value = await getPaymentHistory() } catch {}
}

onMounted(loadHistory)
onMounted(() => {
  if (userStore.user?.org_id && userStore.user?.role === 'user') {
    ElMessage.warning(t('payment.messages.orgMemberBlocked'))
    router.replace('/dashboard')
  }
})
onUnmounted(stopPolling)
</script>

<style scoped>
.pay-layout { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; align-items: start; }

.section { margin-bottom: 20px; }
.section-label {
  font-size: 12px; font-weight: 600; color: var(--color-text-secondary);
  margin-bottom: 8px;
}

.amount-grid {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 12px;
}
.amount-btn {
  padding: 10px 0; border-radius: 6px; border: 1px solid var(--color-border);
  background: #fff; font-size: 15px; font-weight: 600; color: var(--color-text-primary);
  cursor: pointer; font-family: var(--font-mono); transition: all var(--transition-fast);
}
.amount-btn:hover { border-color: var(--color-primary); color: var(--color-primary); }
.amount-btn.active {
  border-color: var(--color-primary); background: var(--color-primary-bg);
  color: var(--color-primary-dark);
}

.custom-row { display: flex; align-items: center; gap: 8px; }
.custom-row label { font-size: 12px; color: var(--color-text-muted); white-space: nowrap; }
.custom-input {
  flex: 1; height: 34px; border: 1px solid var(--color-border); border-radius: 6px;
  padding: 0 10px; font-size: 14px; font-family: var(--font-mono); color: var(--color-text-primary);
  outline: none; background: #fff;
}
.custom-input:focus { border-color: var(--color-primary); }

.method-row { display: flex; gap: 8px; }
.method-btn {
  flex: 1; padding: 10px 14px; border-radius: 6px; border: 1px solid var(--color-border);
  background: #fff; cursor: pointer; display: flex; align-items: center; gap: 8px;
  font-size: 13px; color: var(--color-text-secondary); transition: all var(--transition-fast);
  font-family: var(--font-sans);
}
.method-btn:hover { border-color: var(--color-primary); }
.method-btn.active {
  border-color: var(--color-primary); background: var(--color-primary-bg);
  color: var(--color-primary-dark);
}
.method-icon { flex-shrink: 0; }
.method-icon-image {
  width: 22px;
  height: 22px;
  display: block;
  border-radius: 6px;
}
.legal-confirm {
  display: grid;
  grid-template-columns: 16px 1fr;
  gap: 8px;
  align-items: flex-start;
  margin: -4px 0 14px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.6;
}
.legal-confirm input {
  width: 14px;
  height: 14px;
  margin-top: 3px;
  accent-color: var(--color-primary);
}
.legal-confirm a {
  color: var(--color-primary-dark);
  font-weight: 700;
  text-decoration: none;
}
.legal-confirm a:hover { text-decoration: underline; }

.pay-btn {
  width: 100%; padding: 10px 0; border-radius: 8px; border: none;
  background: var(--color-primary); color: #fff; font-size: 14px; font-weight: 600;
  cursor: pointer; font-family: var(--font-sans); transition: opacity var(--transition-fast);
}
.pay-btn:hover:not(:disabled) { opacity: 0.9; }
.pay-btn:disabled { opacity: 0.4; cursor: not-allowed; }

/* Status pills */
.status-pill {
  font-size: 11px; padding: 2px 8px; border-radius: 10px; font-weight: 500;
}
.status-pill.paid { background: #ecfdf5; color: var(--color-success); }
.status-pill.pending { background: #fffbeb; color: var(--color-warning); }
.status-pill.failed { background: #fef2f2; color: var(--color-danger); }
.status-pill.refunded { background: var(--color-bg-secondary); color: var(--color-text-muted); }

/* Mock section */
/* QR section */
.qr-section { margin-top: 24px; }
.qr-divider { height: 1px; background: var(--color-border-light); margin-bottom: 24px; }
.qr-content { text-align: center; }
.qr-hint { font-size: 13px; color: var(--color-text-secondary); margin-bottom: 14px; }
.qr-frame {
  display: inline-block; padding: 16px; border: 1px solid var(--color-border);
  border-radius: 12px; background: #fff;
}
.qr-img { width: 180px; height: 180px; border-radius: 4px; }
.qr-loading {
  width: 180px; height: 180px; display: flex; align-items: center;
  justify-content: center; font-size: 12px; color: var(--color-text-muted);
}
.qr-order { margin-top: 10px; font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono); }
.qr-polling { margin-top: 6px; font-size: 11px; color: var(--color-primary); font-family: var(--font-mono); }

@media (max-width: 900px) {
  .pay-layout { grid-template-columns: 1fr; }
}
</style>
