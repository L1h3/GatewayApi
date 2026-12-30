<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">模型别名管理</h2>
        <p class="page-desc">配置全局模型别名，将公开名称映射到实际模型名称</p>
      </div>
      <button class="btn-primary" @click="showAdd">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
        添加别名
      </button>
    </div>

    <div class="table-card">
      <TableSkeleton v-if="loading" :rows="6" :columns="[1.4, 1.6, 1, 1.2, 1.4]" />
      <table v-else class="data-table">
        <thead>
          <tr>
            <th>公开别名</th>
            <th>目标模型</th>
            <th>状态</th>
            <th>创建时间</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in aliases" :key="row.id" class="data-row">
            <td><code class="cell-code-cyan">{{ row.alias }}</code></td>
            <td><span class="tech-badge badge-purple"><i class="badge-dot"></i>{{ row.target_model }}</span></td>
            <td><el-switch v-model="row.is_active" @change="handleToggle(row)" size="small" /></td>
            <td><span class="cell-time">{{ formatServerDateTime(row.created_at) }}</span></td>
            <td>
              <div class="action-group">
                <button class="btn-ghost" @click="showEdit(row)">编辑</button>
                <button class="btn-ghost btn-danger" @click="handleDelete(row)">删除</button>
              </div>
            </td>
          </tr>
          <tr v-if="!loading && aliases.length === 0">
            <td colspan="5" class="table-empty">暂无模型别名</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Add/Edit Dialog -->
    <el-dialog v-model="dialogVisible" :title="editing ? '编辑模型别名' : '添加模型别名'" width="500px" destroy-on-close class="dark-dialog">
      <el-form :model="form" label-position="top" class="dark-form">
        <el-form-item label="公开别名">
          <el-input v-model="form.alias" placeholder="如: gpt-4-latest" />
          <div class="form-hint">用户请求中使用的模型名称</div>
        </el-form-item>
        <el-form-item label="目标模型">
          <el-input v-model="form.target_model" placeholder="如: gpt-4o" />
          <div class="form-hint">实际映射到的供应商模型名称</div>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="dialogVisible = false">取消</button>
        <button class="btn-primary" @click="handleSave" :disabled="saving">{{ saving ? '保存中...' : '保存' }}</button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getModelAliases, createModelAlias, updateModelAlias, deleteModelAlias } from '../api'
import TableSkeleton from '../components/TableSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'

const aliases = ref([])
const loading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const editing = ref(false)
const editingId = ref('')

const defaultForm = () => ({ alias: '', target_model: '', is_active: true })
const form = reactive(defaultForm())

async function load() {
  loading.value = true
  try { aliases.value = await getModelAliases() } finally { loading.value = false }
}

function showAdd() {
  editing.value = false
  Object.assign(form, defaultForm())
  dialogVisible.value = true
}

function showEdit(row) {
  editing.value = true
  editingId.value = row.id
  Object.assign(form, { alias: row.alias, target_model: row.target_model, is_active: row.is_active })
  dialogVisible.value = true
}

async function handleSave() {
  if (!form.alias || !form.target_model) {
    ElMessage.warning('请填写别名和目标模型')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await updateModelAlias(editingId.value, form)
    } else {
      await createModelAlias(form)
    }
    ElMessage.success('保存成功')
    dialogVisible.value = false
    load()
  } finally { saving.value = false }
}

async function handleToggle(row) {
  await updateModelAlias(row.id, { is_active: row.is_active })
}

async function handleDelete(row) {
  await ElMessageBox.confirm(
    `确定删除别名「${row.alias}」？`, '删除别名',
    { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
  )
  await deleteModelAlias(row.id)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
.dark-page { min-height: 100%; }
.page-title { font-family: 'Outfit', var(--font-sans); font-size: 24px; font-weight: 800; letter-spacing: -0.03em; color: #e8eaed; }
.page-desc { font-size: 13px; color: #8b9ab5; margin-top: 2px; }

.tech-card { background: #10131a; border: 1px solid rgba(255,255,255,0.06); border-radius: 14px; overflow: hidden; }
.tech-card .card-body { padding: 0; }

.btn-primary {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 0 16px; height: 34px;
  background: linear-gradient(135deg, #00d4ff 0%, #3b82f6 100%);
  color: #07080a; font-weight: 600; font-size: 13px;
  border: none; border-radius: 8px; cursor: pointer;
  font-family: 'Outfit', var(--font-sans); letter-spacing: -0.01em; transition: all 0.2s;
}
.btn-primary:hover { opacity: 0.9; transform: translateY(-1px); }
.btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }

.btn-ghost {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 0 12px; height: 30px; background: transparent;
  color: #8b9ab5; font-size: 12.5px; font-weight: 500;
  border: 1px solid rgba(255,255,255,0.06); border-radius: 6px; cursor: pointer;
  transition: all 0.15s; font-family: var(--font-sans);
}
.btn-ghost:hover { border-color: rgba(255,255,255,0.12); color: #e8eaed; background: rgba(255,255,255,0.02); }
.btn-ghost.btn-danger { color: #f43f5e; }
.btn-ghost.btn-danger:hover { border-color: rgba(244,63,94,0.3); }

.action-group { display: flex; gap: 4px; align-items: center; }

.cell-code-cyan {
  font-size: 12.5px; font-weight: 600; color: #00d4ff;
  font-family: 'JetBrains Mono', var(--font-mono);
  background: rgba(0,212,255,0.06); padding: 2px 8px; border-radius: 5px;
}
.cell-time { font-size: 12px; color: #4a5568; font-family: 'JetBrains Mono', var(--font-mono); }

.tech-badge {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 10px; border-radius: 6px;
  font-size: 11.5px; font-weight: 500;
  font-family: 'JetBrains Mono', var(--font-mono); letter-spacing: 0.01em;
}
.badge-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.badge-purple { color: #8b5cf6; background: rgba(139,92,246,0.08); }
.badge-purple .badge-dot { background: #8b5cf6; box-shadow: 0 0 6px rgba(139,92,246,0.4); }

.form-hint { font-size: 11px; color: #64748b; margin-top: 4px; }

.empty-state { text-align: center; padding: 48px 24px; }
.empty-text { font-size: 13px; color: #4a5568; }


/* Dialog dark overrides */
:deep(.el-dialog) { background: #10131a; border: 1px solid rgba(255,255,255,0.06); }
:deep(.el-dialog__header) { border-color: rgba(255,255,255,0.06); }
:deep(.el-dialog__title) { color: #e8eaed; }
:deep(.el-input__wrapper) { background: #0c0e12; box-shadow: 0 0 0 1px rgba(255,255,255,0.06) inset; }
:deep(.el-input__inner) { color: #e8eaed; }
</style>
