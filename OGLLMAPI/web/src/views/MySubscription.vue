<template>
  <div>
    <div class="page-header">
      <div>
        <h2>我的订阅</h2>
        <p class="page-desc">查看当前订阅状态与可购买套餐</p>
      </div>
    </div>

    <!-- 当前订阅 -->
    <div class="content-card" style="margin-bottom:14px">
      <div class="card-header"><h3>当前订阅</h3></div>
      <div class="card-body-pad">
        <el-skeleton v-if="loading" :rows="3" animated />
        <template v-else-if="subscription">
          <div class="sub-metrics">
            <div class="sub-metric">
              <div class="sub-metric-label">套餐</div>
              <div class="sub-metric-val">{{ subscription.plan_name }}</div>
              <span class="status-badge" :class="subscription.status">
                {{ subscription.status === 'active' ? '生效中' : subscription.status }}
              </span>
            </div>
            <div class="sub-metric">
              <div class="sub-metric-label">Token 用量</div>
              <div class="sub-metric-val">
                {{ formatNum(subscription.tokens?.used) }}
                <span class="sub-metric-sep">/</span>
                {{ subscription.tokens?.limit > 0 ? formatNum(subscription.tokens.limit) : '无限' }}
              </div>
              <div class="prog-track"><div class="prog-fill" :style="{ width: tokenPercent + '%' }"></div></div>
            </div>
            <div class="sub-metric">
              <div class="sub-metric-label">请求次数</div>
              <div class="sub-metric-val">
                {{ subscription.requests?.used }}
                <span class="sub-metric-sep">/</span>
                {{ subscription.requests?.limit > 0 ? subscription.requests.limit : '无限' }}
              </div>
              <div class="prog-track"><div class="prog-fill" :style="{ width: requestPercent + '%' }"></div></div>
            </div>
            <div class="sub-metric">
              <div class="sub-metric-label">有效期至</div>
              <div class="sub-metric-val">{{ subscription.period_end?.slice(0,10) }}</div>
              <div class="sub-metric-hint">自动续期: {{ subscription.auto_renew ? '是' : '否' }}</div>
            </div>
          </div>
        </template>
        <template v-else>
          <div class="empty-hint">您还没有订阅套餐，请选择以下套餐开始使用</div>
        </template>
      </div>
    </div>

    <!-- 可购买套餐 -->
    <div class="content-card">
      <div class="card-header"><h3>可购买套餐</h3></div>
      <div class="card-body-pad">
        <div v-if="loading" class="plans-grid" aria-busy="true" aria-label="正在加载套餐">
          <div v-for="item in 3" :key="item" class="plan-card">
            <el-skeleton :rows="6" animated />
          </div>
        </div>
        <div class="plans-grid" v-else-if="availablePlans.length">
          <div v-for="(plan, idx) in availablePlans" :key="plan.id"
            :class="['plan-card', { recommended: idx === 1 }]">
            <div v-if="idx === 1" class="plan-badge">推荐</div>
            <div class="plan-name">{{ plan.name }}</div>
            <div class="plan-price-row">
              <span class="plan-yen">&yen;</span>
              <span class="plan-price">{{ plan.price }}</span>
            </div>
            <div class="plan-cycle">/ {{ cycleLabel(plan.billing_cycle) }}</div>
            <div class="plan-divider"></div>
            <ul class="plan-features">
              <li>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                Token 额度: {{ plan.quota_tokens > 0 ? (plan.quota_tokens / 10000).toFixed(0) + ' 万' : '无限' }}
              </li>
              <li>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                请求次数: {{ plan.quota_requests > 0 ? plan.quota_requests + ' 次' : '无限' }}
              </li>
              <li>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                金额额度: {{ plan.quota_amount > 0 ? '¥' + plan.quota_amount : '无限' }}
              </li>
              <li>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                RPM 限制: {{ plan.rate_limit }}
              </li>
              <li>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                用户组: {{ plan.user_group }}
              </li>
            </ul>
            <button :class="['plan-btn', { primary: idx === 1 }]" @click="subscribe(plan)" :disabled="subscribing === plan.id">
              {{ subscribing === plan.id ? '处理中...' : '立即订阅' }}
            </button>
          </div>
        </div>
        <p v-if="!loading && availablePlans.length" class="subscription-legal-note">
          订阅前请阅读
          <RouterLink to="/billing-terms" target="_blank">充值与退款规则</RouterLink>
          。继续订阅表示你同意余额扣款、额度结算、自动续费和退款处理规则。
        </p>
        <div v-else-if="!loading" class="empty-hint">暂无可购买套餐</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getMySubscription, getAvailablePlans, subscribePlan } from '../api/index.js'

const loading = ref(false)
const subscription = ref(null)
const availablePlans = ref([])
const subscribing = ref(null)

const formatNum = n => n >= 10000 ? (n / 10000).toFixed(1) + '万' : (n || 0).toLocaleString()
const cycleLabel = c => ({ daily: '天', weekly: '周', monthly: '月', quarterly: '季', yearly: '年' }[c] || c)

const tokenPercent = computed(() => {
  if (!subscription.value?.tokens || subscription.value.tokens.limit <= 0) return 0
  return Math.min(100, Math.round(subscription.value.tokens.used / subscription.value.tokens.limit * 100))
})
const requestPercent = computed(() => {
  if (!subscription.value?.requests || subscription.value.requests.limit <= 0) return 0
  return Math.min(100, Math.round(subscription.value.requests.used / subscription.value.requests.limit * 100))
})

const loadData = async () => {
  loading.value = true
  try {
    const res = await getMySubscription()
    subscription.value = res.subscription
  } catch {}
  try {
    availablePlans.value = await getAvailablePlans()
  } catch {}
  loading.value = false
}

const subscribe = async (plan) => {
  try {
    await ElMessageBox.confirm(
      `确定订阅「${plan.name}」？将从余额扣除 ¥${plan.price}，并默认开启自动续费。继续表示你已阅读并同意充值与退款规则。`,
      '确认订阅',
      { confirmButtonText: '同意并订阅', cancelButtonText: '取消', type: 'warning' }
    )
    subscribing.value = plan.id
    await subscribePlan({
      plan_id: plan.id,
      payment_method: 'balance',
      auto_renew: true,
      accepted_billing_terms: true,
      legal_versions: { billing: 'v0.3' },
    })
    ElMessage.success('订阅成功')
    loadData()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(e?.response?.data?.detail || '订阅失败')
  }
  subscribing.value = null
}

onMounted(() => loadData())
</script>

<style scoped>
/* ── Subscription metrics ── */
.sub-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0; }

.sub-metric {
  padding: 16px 20px;
  border-right: 1px solid var(--color-border-light);
}
.sub-metric:last-child { border-right: none; }
.sub-metric-label { font-size: 12px; color: var(--color-text-muted); margin-bottom: 6px; }
.sub-metric-val {
  font-size: 18px; font-weight: 700; color: var(--color-text-primary);
  font-family: var(--font-mono); letter-spacing: -0.02em; margin-bottom: 6px;
}
.sub-metric-sep { color: var(--color-text-muted); font-weight: 400; margin: 0 2px; }
.sub-metric-hint { font-size: 11px; color: var(--color-text-muted); }

.status-badge {
  display: inline-flex; align-items: center; padding: 2px 8px; border-radius: 9999px;
  font-size: 11px; font-weight: 600;
}
.status-badge.active { color: var(--color-primary); background: rgba(124,58,237,0.06); }

.prog-track {
  height: 4px; background: var(--color-border-light); border-radius: 2px;
  overflow: hidden;
}
.prog-fill { height: 100%; border-radius: 2px; background: var(--color-primary); transition: width 0.3s; }

/* ── Plan cards ── */
.plans-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }

.plan-card {
  border: 1px solid var(--color-border); border-radius: 10px;
  padding: 24px; text-align: center; transition: all 0.15s;
  background: #fff; position: relative;
}
.plan-card:hover { border-color: var(--color-primary); box-shadow: 0 2px 12px rgba(124,58,237,0.08); }
.plan-card.recommended {
  border-color: var(--color-primary); box-shadow: 0 2px 16px rgba(124,58,237,0.10);
}

.plan-badge {
  position: absolute; top: -1px; right: 20px;
  background: var(--color-primary); color: #fff;
  font-size: 11px; font-weight: 600; padding: 3px 12px;
  border-radius: 0 0 6px 6px;
}

.plan-name { font-size: 16px; font-weight: 700; color: var(--color-text-primary); margin-bottom: 8px; }
.plan-price-row { display: flex; align-items: baseline; justify-content: center; gap: 1px; }
.plan-yen { font-size: 16px; font-weight: 600; color: var(--color-primary); font-family: var(--font-mono); }
.plan-price {
  font-size: 32px; font-weight: 800; font-family: var(--font-mono);
  color: var(--color-primary); letter-spacing: -0.03em;
}
.plan-cycle { font-size: 12px; color: var(--color-text-muted); margin-bottom: 16px; }
.plan-divider { height: 1px; background: var(--color-border-light); margin: 0 -24px 16px; }

.plan-features { list-style: none; text-align: left; margin-bottom: 20px; padding: 0; }
.plan-features li {
  font-size: 13px; color: var(--color-text-secondary); padding: 5px 0;
  display: flex; align-items: center; gap: 8px;
}
.plan-features li svg { color: var(--color-primary); flex-shrink: 0; opacity: 0.6; }

.plan-btn {
  width: 100%; padding: 9px 0; border-radius: 6px;
  border: 1px solid var(--color-primary); background: transparent;
  color: var(--color-primary); font-size: 13px; font-weight: 600;
  cursor: pointer; font-family: var(--font-sans); transition: all 0.15s;
}
.plan-btn:hover:not(:disabled) { background: var(--color-primary); color: #fff; }
.plan-btn.primary { background: var(--color-primary); color: #fff; }
.plan-btn.primary:hover:not(:disabled) { opacity: 0.9; }
.plan-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.subscription-legal-note {
  margin: 16px 0 0;
  padding: 10px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.7;
}
.subscription-legal-note a {
  color: var(--color-primary-dark);
  font-weight: 700;
  text-decoration: none;
}
.subscription-legal-note a:hover { text-decoration: underline; }

.empty-hint {
  text-align: center; padding: 40px 0; color: var(--color-text-muted); font-size: 13px;
  display: flex; flex-direction: column; align-items: center; gap: 4px;
}

@media (max-width: 1024px) {
  .sub-metrics { grid-template-columns: repeat(2, 1fr); }
  .sub-metric:nth-child(2) { border-right: none; }
}
@media (max-width: 768px) {
  .sub-metrics { grid-template-columns: 1fr; }
  .sub-metric { border-right: none; border-bottom: 1px solid var(--color-border-light); }
  .sub-metric:last-child { border-bottom: none; }
  .plans-grid { grid-template-columns: 1fr; }
}
</style>
