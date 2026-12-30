<template>
  <transition name="service-status-fade">
    <div v-if="state.active" class="service-status-overlay" role="alert" aria-live="assertive">
      <div class="service-status-card">
        <div class="service-status-mark">
          <span></span>
        </div>
        <p class="service-status-kicker">SERVICE UNAVAILABLE</p>
        <h1>{{ state.title || '服务器正在抢修' }}</h1>
        <p class="service-status-message">
          {{ state.message || '服务暂时不可用，技术团队正在处理，请稍后再试。' }}
        </p>
        <div class="service-status-meta">
          <span v-if="state.statusCode">HTTP {{ state.statusCode }}</span>
          <span v-if="state.failures">连续异常 {{ state.failures }} 次</span>
          <span v-if="startedAt">开始提示 {{ startedAt }}</span>
        </div>
        <div v-if="state.detail" class="service-status-detail">
          {{ state.detail }}
        </div>
        <div class="service-status-actions">
          <button class="primary" @click="reloadPage">刷新重试</button>
          <button class="secondary" @click="clearServiceStatus">继续浏览</button>
        </div>
        <p class="service-status-footnote">
          如果你正在进行充值、调用或生成任务，请先不要重复提交，等待服务恢复后再确认结果。
        </p>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { computed } from 'vue'
import { serviceStatusState as state, clearServiceStatus } from '../utils/service-status'

const startedAt = computed(() => {
  if (!state.since) return ''
  const date = new Date(state.since)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
})

function reloadPage() {
  window.location.reload()
}
</script>

<style scoped>
.service-status-overlay {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: grid;
  place-items: center;
  padding: 24px;
  background:
    radial-gradient(circle at 18% 18%, rgba(251, 113, 133, 0.18), transparent 30%),
    radial-gradient(circle at 78% 24%, rgba(245, 158, 11, 0.16), transparent 28%),
    linear-gradient(135deg, rgba(15, 23, 42, 0.82), rgba(30, 41, 59, 0.9));
  backdrop-filter: blur(10px);
}

.service-status-card {
  width: min(520px, 100%);
  padding: 34px;
  border-radius: 24px;
  color: #172033;
  background: rgba(255, 255, 255, 0.95);
  border: 1px solid rgba(255, 255, 255, 0.72);
  box-shadow: 0 24px 80px rgba(15, 23, 42, 0.34);
}

.service-status-mark {
  width: 52px;
  height: 52px;
  display: grid;
  place-items: center;
  margin-bottom: 18px;
  border-radius: 18px;
  background: linear-gradient(135deg, #fb7185, #f97316);
  box-shadow: 0 12px 30px rgba(249, 115, 22, 0.32);
}

.service-status-mark span {
  width: 8px;
  height: 28px;
  border-radius: 999px;
  background: #fff;
  position: relative;
}

.service-status-mark span::after {
  content: '';
  position: absolute;
  left: 50%;
  bottom: -9px;
  width: 8px;
  height: 8px;
  transform: translateX(-50%);
  border-radius: 999px;
  background: #fff;
}

.service-status-kicker {
  margin: 0 0 8px;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.16em;
  color: #f97316;
}

h1 {
  margin: 0;
  font-size: 30px;
  line-height: 1.15;
  letter-spacing: -0.04em;
}

.service-status-message {
  margin: 14px 0 0;
  color: #475569;
  font-size: 15px;
  line-height: 1.75;
}

.service-status-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 18px;
}

.service-status-meta span {
  padding: 5px 9px;
  border-radius: 999px;
  color: #9a3412;
  background: #fff7ed;
  border: 1px solid #fed7aa;
  font-size: 12px;
  font-weight: 700;
}

.service-status-detail {
  margin-top: 14px;
  padding: 12px 14px;
  border-radius: 12px;
  color: #7f1d1d;
  background: #fef2f2;
  border: 1px solid #fecaca;
  font-size: 12px;
  line-height: 1.6;
  word-break: break-word;
}

.service-status-actions {
  display: flex;
  gap: 10px;
  margin-top: 22px;
}

.service-status-actions button {
  height: 38px;
  padding: 0 16px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
  transition: transform 0.14s, box-shadow 0.14s, border-color 0.14s;
}

.service-status-actions button:hover {
  transform: translateY(-1px);
}

.service-status-actions .primary {
  color: #fff;
  background: #f97316;
  border: 1px solid #f97316;
  box-shadow: 0 10px 24px rgba(249, 115, 22, 0.24);
}

.service-status-actions .secondary {
  color: #475569;
  background: #fff;
  border: 1px solid #cbd5e1;
}

.service-status-footnote {
  margin: 16px 0 0;
  color: #64748b;
  font-size: 12px;
  line-height: 1.6;
}

.service-status-fade-enter-active,
.service-status-fade-leave-active {
  transition: opacity 0.18s ease;
}

.service-status-fade-enter-from,
.service-status-fade-leave-to {
  opacity: 0;
}

@media (max-width: 640px) {
  .service-status-card {
    padding: 26px;
  }

  h1 {
    font-size: 25px;
  }

  .service-status-actions {
    flex-direction: column;
  }
}
</style>
