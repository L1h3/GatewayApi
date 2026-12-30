<template>
  <div class="table-skeleton" :class="{ 'is-card': card }" aria-busy="true" :aria-label="label">
    <div v-if="showHeader" class="table-skeleton-head" :style="gridStyle">
      <span v-for="(weight, index) in weights" :key="index" class="table-skeleton-bar" :style="{ width: headerWidth(index) }"></span>
    </div>
    <div v-for="row in rows" :key="row" class="table-skeleton-row" :style="{ ...gridStyle, height: `${rowHeight}px` }">
      <span v-for="(weight, index) in weights" :key="index" class="table-skeleton-cell">
        <template v-if="index === 0">
          <span class="table-skeleton-dot"></span>
          <span class="table-skeleton-lines">
            <span class="table-skeleton-bar" style="width: 58%"></span>
            <span class="table-skeleton-bar table-skeleton-bar--sm" style="width: 80%"></span>
          </span>
        </template>
        <span v-else class="table-skeleton-bar" :style="{ width: bodyWidth(index) }"></span>
      </span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  rows: { type: Number, default: 6 },
  columns: { type: Array, default: () => [2.6, 1.2, 1, 1, 1, 1.4] },
  rowHeight: { type: Number, default: 58 },
  showHeader: { type: Boolean, default: true },
  card: { type: Boolean, default: false },
  label: { type: String, default: '正在加载列表' },
})

const weights = computed(() => (props.columns.length ? props.columns : [1]))
const gridStyle = computed(() => ({ gridTemplateColumns: weights.value.map(weight => `${weight}fr`).join(' ') }))

const HEADER_WIDTHS = ['38%', '52%', '46%', '44%', '40%', '56%', '42%', '48%']
const BODY_WIDTHS = ['54%', '56%', '44%', '40%', '36%', '62%', '42%', '48%']

function headerWidth(index) {
  return HEADER_WIDTHS[index % HEADER_WIDTHS.length]
}

function bodyWidth(index) {
  return BODY_WIDTHS[(index - 1 + BODY_WIDTHS.length) % BODY_WIDTHS.length]
}
</script>

<style scoped>
.table-skeleton { padding: 0 20px; }
.table-skeleton.is-card { border: 1px solid var(--color-border); border-radius: var(--radius-md); background: #fff; }
.table-skeleton-head,
.table-skeleton-row {
  display: grid;
  align-items: center;
  gap: 16px;
}
.table-skeleton-head { height: 44px; border-bottom: 1px solid var(--color-border); }
.table-skeleton-row { border-bottom: 1px solid var(--color-border-light); }
.table-skeleton-row:last-child { border-bottom: 0; }
.table-skeleton-cell { display: flex; align-items: center; gap: 10px; min-width: 0; }
.table-skeleton-dot { width: 8px; height: 8px; flex: 0 0 8px; border-radius: 50%; background: #e8e2f4; }
.table-skeleton-lines { display: flex; flex: 1; flex-direction: column; gap: 7px; min-width: 0; }
.table-skeleton-bar {
  display: block;
  height: 11px;
  border-radius: 5px;
  background: linear-gradient(90deg, #f1eef7 25%, #e8e2f4 37%, #f1eef7 63%);
  background-size: 400% 100%;
  animation: table-skeleton-shimmer 1.3s ease infinite;
}
.table-skeleton-bar--sm { height: 8px; opacity: .8; }
@keyframes table-skeleton-shimmer { 0% { background-position: 100% 50%; } 100% { background-position: 0 50%; } }
@media (prefers-reduced-motion: reduce) {
  .table-skeleton-bar { animation: none; }
}
</style>
