<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">订阅管理</h2>
        <p class="page-desc">管理套餐计划与用户订阅记录</p>
      </div>
      <button class="btn-primary" @click="showCreatePlan = true">创建套餐</button>
    </div>

    <!-- 套餐列表 -->
    <div class="tech-card" style="margin-bottom: 20px">
      <div class="card-header"><h3>套餐计划</h3></div>
      <div class="card-body">
        <div class="table-card">
          <TableSkeleton v-if="loading" :rows="5" :columns="[1.6, 1, 1, 1.4, 1.4, 1.2]" />
          <table v-else class="data-table">
            <thead>
              <tr>
                <th>套餐名称</th>
                <th>价格</th>
                <th>周期</th>
                <th>Token 额度</th>
                <th>请求额度</th>
                <th>金额额度</th>
                <th>用户组</th>
                <th>RPM</th>
                <th>状态</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in plans" :key="row.id" class="data-row">
                <td><span class="cell-primary">{{ row.name }}</span></td>
                <td><span class="cell-price">¥{{ row.price }}</span></td>
                <td>{{ row.billing_cycle }}</td>
                <td><span class="cell-text">{{ row.quota_tokens > 0 ? (row.quota_tokens / 10000).toFixed(0) + '万' : '无限' }}</span></td>
                <td><span class="cell-text">{{ row.quota_requests > 0 ? row.quota_requests : '无限' }}</span></td>
                <td><span class="cell-text">{{ row.quota_amount > 0 ? '¥' + row.quota_amount : '无限' }}</span></td>
                <td><span class="tech-badge badge-purple"><i class="badge-dot"></i>{{ row.user_group }}</span></td>
                <td>{{ row.rate_limit }}</td>
                <td>
                  <span class="tech-badge" :class="row.is_active ? 'badge-green' : 'badge-muted'">
                    <i class="badge-dot"></i>
                    {{ row.is_active ? '启用' : '停用' }}
                  </span>
                </td>
                <td>
                  <div class="action-group">
                    <button class="btn-ghost" @click="editPlan(row)">编辑</button>
                    <button class="btn-ghost" :class="row.is_active ? 'btn-warn' : 'btn-success'" @click="togglePlan(row)">
                      {{ row.is_active ? '停用' : '启用' }}
                    </button>
                  </div>
                </td>
              </tr>
              <tr v-if="!plans.length && !loading">
                <td colspan="10" class="table-empty">暂无套餐</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 订阅记录 -->
    <div class="tech-card">
      <div class="card-header">
        <h3>订阅记录</h3>
        <DarkSelect v-model="subStatus" :options="subStatusOptions" placeholder="全部状态" :filterable="false" style="width:120px" @change="loadSubscriptions" />
      </div>
      <div class="card-body">
        <div class="table-card">
          <TableSkeleton v-if="subLoading" :rows="5" :columns="[1.4, 1.2, 1, 1.2, 1.2, 1.4, 1]" />
          <table v-else class="data-table">
            <thead>
              <tr>
                <th>用户</th>
                <th>套餐</th>
                <th>状态</th>
                <th class="right">已用Token</th>
                <th class="right">已用请求</th>
                <th class="right">已用金额</th>
                <th>自动续期</th>
                <th>有效期</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in subscriptions" :key="row.id" class="data-row">
                <td><span class="cell-name">{{ row.username || row.user_id }}</span></td>
                <td><span class="cell-name">{{ row.plan_name || row.plan_id }}</span></td>
                <td>
                  <span class="tech-badge" :class="row.status === 'active' ? 'badge-green' : 'badge-muted'">
                    <i class="badge-dot"></i>{{ row.status }}
                  </span>
                </td>
                <td class="right"><span class="cell-mono">{{ (row.used_tokens || 0).toLocaleString() }}</span></td>
                <td class="right"><span class="cell-mono">{{ row.used_requests || 0 }}</span></td>
                <td class="right"><span class="cell-mono">¥{{ (row.used_amount || 0).toFixed(2) }}</span></td>
                <td>
                  <span class="tech-badge" :class="row.auto_renew ? 'badge-cyan' : 'badge-muted'">
                    <i class="badge-dot"></i>{{ row.auto_renew ? '是' : '否' }}
                  </span>
                </td>
                <td><span class="cell-time">{{ row.period_start?.slice(0,10) }} ~ {{ row.period_end?.slice(0,10) }}</span></td>
              </tr>
              <tr v-if="!subscriptions.length && !subLoading">
                <td colspan="8" class="table-empty">暂无订阅记录</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 创建/编辑套餐弹窗 -->
    <el-dialog :title="editingPlan ? '编辑套餐' : '创建套餐'" v-model="showCreatePlan" width="520px" class="dark-dialog">
      <el-form :model="planForm" label-position="top" class="dark-form">
        <el-form-item label="套餐名称"><el-input v-model="planForm.name" /></el-form-item>
        <div class="form-grid">
          <el-form-item label="价格(元)"><el-input-number v-model="planForm.price" :min="0" :precision="2" style="width:100%" /></el-form-item>
          <el-form-item label="计费周期">
            <DarkSelect v-model="planForm.billing_cycle" :options="billingCycleOptions" :filterable="false" style="width:100%" />
          </el-form-item>
        </div>
        <div class="form-grid">
          <el-form-item label="Token额度">
            <el-input-number v-model="planForm.quota_tokens" :min="0" :step="100000" style="width:100%" />
            <div class="form-hint">0 = 无限</div>
          </el-form-item>
          <el-form-item label="请求额度"><el-input-number v-model="planForm.quota_requests" :min="0" style="width:100%" /></el-form-item>
        </div>
        <div class="form-grid">
          <el-form-item label="金额额度"><el-input-number v-model="planForm.quota_amount" :min="0" :precision="2" style="width:100%" /></el-form-item>
          <el-form-item label="用户组">
            <DarkSelect v-model="planForm.user_group" :options="userGroupOptions" :filterable="false" style="width:100%" />
          </el-form-item>
        </div>
        <el-form-item label="RPM限制"><el-input-number v-model="planForm.rate_limit" :min="0" style="width:100%" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="planForm.description" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="showCreatePlan = false">取消</button>
        <button class="btn-primary" @click="savePlan" :disabled="saving">{{ saving ? '保存中...' : '保存' }}</button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getSubscriptionPlans, createSubscriptionPlan, updateSubscriptionPlan, getSubscriptionList } from '../api/index.js'
import DarkSelect from '../components/DarkSelect.vue'
import TableSkeleton from '../components/TableSkeleton.vue'

const subStatusOptions = [
  { value: '', label: '全部' },
  { value: 'active', label: '生效中' },
  { value: 'expired', label: '已过期' },
  { value: 'cancelled', label: '已取消' },
]

const billingCycleOptions = [
  { value: 'daily', label: '日' },
  { value: 'weekly', label: '周' },
  { value: 'monthly', label: '月' },
  { value: 'quarterly', label: '季' },
  { value: 'yearly', label: '年' },
]

const userGroupOptions = ['free', 'basic', 'pro', 'enterprise']

const loading = ref(false)
const subLoading = ref(false)
const saving = ref(false)
const plans = ref([])
const subscriptions = ref([])
const subStatus = ref('')
const showCreatePlan = ref(false)
const editingPlan = ref(null)

const defaultForm = { name: '', price: 0, billing_cycle: 'monthly', quota_tokens: 0, quota_requests: 0, quota_amount: 0, user_group: 'basic', rate_limit: 60, description: '' }
const planForm = ref({ ...defaultForm })

const loadPlans = async () => {
  loading.value = true
  try { plans.value = await getSubscriptionPlans() } catch (e) {}
  loading.value = false
}

const loadSubscriptions = async () => {
  subLoading.value = true
  try {
    const params = { page: 1, size: 50 }
    if (subStatus.value) params.status = subStatus.value
    subscriptions.value = await getSubscriptionList(params)
  } catch (e) {}
  subLoading.value = false
}

const editPlan = (plan) => {
  editingPlan.value = plan
  planForm.value = { ...plan }
  showCreatePlan.value = true
}

const togglePlan = async (plan) => {
  try {
    await updateSubscriptionPlan(plan.id, { is_active: !plan.is_active })
    ElMessage.success(plan.is_active ? '已停用' : '已启用')
    loadPlans()
  } catch (e) {}
}

const savePlan = async () => {
  saving.value = true
  try {
    if (editingPlan.value) {
      await updateSubscriptionPlan(editingPlan.value.id, planForm.value)
    } else {
      await createSubscriptionPlan(planForm.value)
    }
    ElMessage.success('保存成功')
    showCreatePlan.value = false
    editingPlan.value = null
    planForm.value = { ...defaultForm }
    loadPlans()
  } catch (e) {}
  saving.value = false
}

onMounted(() => { loadPlans(); loadSubscriptions() })
</script>

<style scoped>
.dark-page { min-height: 100%; }
.page-title { font-family: var(--font-sans); font-size: 24px; font-weight: 800; letter-spacing: -0.03em; color: var(--color-text-primary); }
.page-desc { font-size: 13px; color: var(--color-text-muted); margin-top: 2px; }

.btn-primary {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 0 16px; height: 34px;
  background: var(--color-primary);
  color: #fff; font-weight: 600; font-size: 13px;
  border: none; border-radius: 8px; cursor: pointer;
  font-family: var(--font-sans); letter-spacing: -0.01em; transition: all 0.2s;
}
.btn-primary:hover { opacity: 0.9; transform: translateY(-1px); }
.btn-primary:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }

.btn-ghost {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 0 12px; height: 30px; background: transparent;
  color: var(--color-text-muted); font-size: 12.5px; font-weight: 500;
  border: 1px solid var(--color-border); border-radius: 6px; cursor: pointer;
  transition: all 0.15s; font-family: var(--font-sans);
}
.btn-ghost:hover { border-color: var(--color-border); color: var(--color-text-primary); background: var(--color-bg-hover); }
.btn-ghost.btn-warn { color: var(--color-warning); }
.btn-ghost.btn-warn:hover { border-color: rgba(245,158,11,0.3); }
.btn-ghost.btn-success { color: var(--color-success); }
.btn-ghost.btn-success:hover { border-color: rgba(16,185,129,0.3); }

.action-group { display: flex; gap: 4px; align-items: center; }

.tech-card { background: #fff; border: 1px solid var(--color-border); border-radius: 14px; overflow: hidden; }
.card-header {
  padding: 16px 20px; border-bottom: 1px solid var(--color-border-light);
  display: flex; align-items: center; justify-content: space-between;
}
.card-header h3 { font-size: 14px; font-weight: 700; color: var(--color-text-primary); font-family: var(--font-sans); letter-spacing: -0.01em; }
.card-body { padding: 0; }

.tech-badge {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 10px; border-radius: 6px;
  font-size: 11.5px; font-weight: 500;
  font-family: var(--font-mono); letter-spacing: 0.01em;
}
.badge-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.badge-cyan { color: var(--color-primary); background: rgba(0,212,255,0.08); }
.badge-cyan .badge-dot { background: var(--color-primary); }
.badge-purple { color: #8b5cf6; background: rgba(139,92,246,0.08); }
.badge-purple .badge-dot { background: #8b5cf6; }
.badge-green { color: var(--color-success); background: rgba(16,185,129,0.08); }
.badge-green .badge-dot { background: var(--color-success); }
.badge-muted { color: var(--color-text-muted); background: rgba(100,116,139,0.08); }
.badge-muted .badge-dot { background: var(--color-text-muted); }

.cell-primary { font-weight: 600; font-size: 13px; color: var(--color-text-primary); }
.cell-text { font-size: 13px; color: var(--color-text-primary); }
.cell-muted { font-size: 12px; color: var(--color-text-muted); }
.cell-time { font-size: 12px; color: var(--color-text-muted); font-family: var(--font-mono); }
.cell-price { font-weight: 600; color: var(--color-primary); font-family: var(--font-mono); font-size: 13px; }
.cell-mono { font-family: var(--font-mono); font-size: 12px; color: var(--color-text-muted); }

.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; }
.form-hint { font-size: 11px; color: var(--color-text-muted); margin-top: 4px; }

.right { text-align: right; }
</style>
