<template>
  <div class="metric-skeleton" :class="{ 'is-card': card }" aria-busy="true" :aria-label="label">
    <div v-for="item in count" :key="item" class="metric-skeleton-card">
      <span class="metric-skeleton-bar metric-skeleton-label"></span>
      <span class="metric-skeleton-bar metric-skeleton-value"></span>
      <span class="metric-skeleton-bar metric-skeleton-sub"></span>
    </div>
  </div>
</template>

<script setup>
defineProps({
  count: { type: Number, default: 4 },
  card: { type: Boolean, default: false },
  label: { type: String, default: '正在加载数据' },
})
</script>

<style scoped>
.metric-skeleton {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 14px;
}
.metric-skeleton-card {
  display: flex;
  flex-direction: column;
  gap: 11px;
  min-height: 108px;
  padding: 16px;
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  background: #fff;
  box-sizing: border-box;
}
.metric-skeleton.is-card { gap: 14px; }
.metric-skeleton-bar {
  display: block;
  height: 11px;
  border-radius: 5px;
  background: linear-gradient(90deg, #f1eef7 25%, #e8e2f4 37%, #f1eef7 63%);
  background-size: 400% 100%;
  animation: metric-skeleton-shimmer 1.3s ease infinite;
}
.metric-skeleton-label { width: 38%; height: 10px; }
.metric-skeleton-value { width: 62%; height: 22px; margin-top: 4px; }
.metric-skeleton-sub { width: 52%; height: 9px; }
@keyframes metric-skeleton-shimmer { 0% { background-position: 100% 50%; } 100% { background-position: 0 50%; } }
@media (prefers-reduced-motion: reduce) {
  .metric-skeleton-bar { animation: none; }
}
</style>
