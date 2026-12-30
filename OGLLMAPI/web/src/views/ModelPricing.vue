<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">模型定价</h2>
        <p class="page-desc">统一管理所有供应商下各模型的输入/输出定价</p>
      </div>
      <div style="display:flex; gap:10px; align-items:center">
        <el-input v-model="search" placeholder="搜索模型名" clearable size="small" style="width:180px" />
      </div>
    </div>

    <div class="table-card">
      <TableSkeleton v-if="loading" :rows="6" :columns="[1.4, 1.4, 1.2, 1, 1, 1, 1, 1.4]" />
      <table v-else class="data-table">
        <thead>
          <tr>
            <th>对外模型名</th>
            <th>上游模型名</th>
            <th>供应商</th>
            <th>接口协议</th>
            <th class="right">输入价 (¥/1M)</th>
            <th class="right">输出价 (¥/1M)</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in filtered" :key="row.id" class="data-row">
            <td>
              <div v-if="row._editing">
                <el-input v-model="row._editData.model_name" size="small" />
              </div>
              <code v-else class="cell-code-cyan">{{ row.model_name }}</code>
            </td>
            <td><span class="cell-secondary">{{ row.upstream_model }}</span></td>
            <td>
              <div class="channel-cell">
                <span class="status-indicator" :class="row.channel_status"></span>
                <span class="cell-text">{{ row.channel_name }}</span>
              </div>
            </td>
            <td><span class="tech-badge badge-blue"><i class="badge-dot"></i>{{ row.channel_provider }}</span></td>
            <td class="right">
              <el-input-number v-if="row._editing" v-model="row._editData.input_price"
                :min="0" :precision="4" size="small" style="width:120px" />
              <span v-else class="cell-price">¥{{ row.input_price.toFixed(4) }}</span>
            </td>
            <td class="right">
              <el-input-number v-if="row._editing" v-model="row._editData.output_price"
                :min="0" :precision="4" size="small" style="width:120px" />
              <span v-else class="cell-price">¥{{ row.output_price.toFixed(4) }}</span>
            </td>
            <td><el-switch v-model="row.is_active" size="small" @change="val => quickToggle(row, val)" /></td>
            <td>
              <template v-if="row._editing">
                <div class="action-group">
                  <button class="btn-ghost btn-success" @click="saveRow(row)" :disabled="row._saving">保存</button>
                  <button class="btn-ghost" @click="cancelEdit(row)">取消</button>
                </div>
              </template>
              <button v-else class="btn-ghost" @click="startEdit(row)">编辑</button>
            </td>
          </tr>
          <tr v-if="!filtered.length">
            <td colspan="8" class="table-empty">暂无数据</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getModelPricing, updateModelPricing } from '../api'
import TableSkeleton from '../components/TableSkeleton.vue'

const models = ref([])
const loading = ref(false)
const search = ref('')

const filtered = computed(() => {
  if (!search.value) return models.value
  const q = search.value.toLowerCase()
  return models.value.filter(m =>
    m.model_name.toLowerCase().includes(q) ||
    m.upstream_model.toLowerCase().includes(q) ||
    m.channel_name.toLowerCase().includes(q)
  )
})

async function load() {
  loading.value = true
  try {
    const data = await getModelPricing()
    models.value = data.map(m => ({ ...m, _editing: false, _saving: false, _editData: {} }))
  } finally { loading.value = false }
}

function startEdit(row) {
  row._editData = { model_name: row.model_name, input_price: row.input_price, output_price: row.output_price }
  row._editing = true
}

function cancelEdit(row) {
  row._editing = false
}

async function saveRow(row) {
  row._saving = true
  try {
    await updateModelPricing(row.id, row._editData)
    row.model_name = row._editData.model_name
    row.input_price = row._editData.input_price
    row.output_price = row._editData.output_price
    row._editing = false
    ElMessage.success('定价已更新')
  } finally { row._saving = false }
}

async function quickToggle(row, val) {
  try {
    await updateModelPricing(row.id, { is_active: val })
    ElMessage.success(val ? '已启用' : '已禁用')
  } catch {
    row.is_active = !val
  }
}

onMounted(load)
</script>

<style scoped>
.dark-page { min-height: 100%; }
.page-title { font-family: 'Outfit', var(--font-sans); font-size: 24px; font-weight: 800; letter-spacing: -0.03em; color: #e8eaed; }
.page-desc { font-size: 13px; color: #8b9ab5; margin-top: 2px; }

.tech-card { background: #10131a; border: 1px solid rgba(255,255,255,0.06); border-radius: 14px; overflow: hidden; }
.tech-card .card-body { padding: 0; }

.btn-ghost {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 0 12px; height: 30px; background: transparent;
  color: #8b9ab5; font-size: 12.5px; font-weight: 500;
  border: 1px solid rgba(255,255,255,0.06); border-radius: 6px; cursor: pointer;
  transition: all 0.15s; font-family: var(--font-sans);
}
.btn-ghost:hover { border-color: rgba(255,255,255,0.12); color: #e8eaed; background: rgba(255,255,255,0.02); }
.btn-ghost.btn-success { color: #10b981; }
.btn-ghost.btn-success:hover { border-color: rgba(16,185,129,0.3); }

.action-group { display: flex; gap: 4px; align-items: center; }

.cell-code-cyan {
  font-size: 12.5px; font-weight: 600; color: #00d4ff;
  font-family: 'JetBrains Mono', var(--font-mono);
  background: rgba(0,212,255,0.06); padding: 2px 8px; border-radius: 5px;
}
.cell-secondary { font-size: 12px; color: #8b9ab5; }
.cell-text { font-size: 12px; color: #e8eaed; }
.cell-price { font-weight: 600; color: #e8eaed; font-family: 'JetBrains Mono', var(--font-mono); font-size: 13px; }

.channel-cell { display: flex; align-items: center; gap: 6px; }
.status-indicator {
  width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0;
}
.status-indicator.active { background: #10b981; box-shadow: 0 0 6px rgba(16,185,129,0.4); }
.status-indicator.degraded { background: #f59e0b; box-shadow: 0 0 6px rgba(245,158,11,0.4); }
.status-indicator.down { background: #f43f5e; box-shadow: 0 0 6px rgba(244,63,94,0.4); }

.tech-badge {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 10px; border-radius: 6px;
  font-size: 11.5px; font-weight: 500;
  font-family: 'JetBrains Mono', var(--font-mono); letter-spacing: 0.01em;
}
.badge-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.badge-blue { color: #3b82f6; background: rgba(59,130,246,0.08); }
.badge-blue .badge-dot { background: #3b82f6; box-shadow: 0 0 6px rgba(59,130,246,0.4); }

.right { text-align: right; }
</style>
