<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">组织管理</h2>
        <p class="page-desc">管理企业内部子公司和外部客户组织</p>
      </div>
      <button class="btn-primary" @click="showAdd" v-if="userStore.isSuperAdmin">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
        添加组织
      </button>
    </div>

    <!-- Card Grid -->
    <div v-if="loading" class="card-grid" aria-busy="true" aria-label="正在加载组织列表">
      <div v-for="item in 6" :key="item" class="item-card">
        <el-skeleton :rows="4" animated />
      </div>
    </div>
    <div v-else class="card-grid">
      <div v-for="row in orgs" :key="row.id" class="item-card" :style="{ opacity: row.is_active ? 1 : 0.5 }">
        <!-- Top: Icon + Name + Type + Status -->
        <div class="org-card-top">
          <div class="org-card-left">
            <div class="org-icon">
              {{ row.type === 'internal' ? '🏢' : '🤝' }}
            </div>
            <div>
              <div class="org-name-row">
                <span class="org-name">{{ row.name }}</span>
                <span class="org-type-tag">
                  {{ row.type === 'internal' ? '内部' : '外部' }}
                </span>
                <span class="status-badge" :class="row.is_active ? 'active' : 'down'">
                  <span class="dot"></span>
                  {{ row.is_active ? '启用' : '禁用' }}
                </span>
              </div>
              <div v-if="row.description" class="org-desc">{{ row.description }}</div>
            </div>
          </div>
          <div class="org-card-actions" v-if="userStore.isSuperAdmin">
            <button class="btn-action" @click="showRecharge(row)">充值</button>
            <button class="btn-action" @click="showAdjust(row)">调账</button>
            <button class="btn-action" @click="showEdit(row)">编辑</button>
            <button class="btn-action danger" @click="handleDelete(row)">删除</button>
          </div>
        </div>

        <!-- Middle: 5-column metrics grid -->
        <div class="item-metrics" style="grid-template-columns: repeat(5, 1fr)">
          <div>
            <div class="metric-label">余额</div>
            <div class="metric-value" :class="{ 'balance-danger': row.balance <= 0 }">
              ¥{{ row.balance.toFixed(2) }}
            </div>
          </div>
          <div>
            <div class="metric-label">额度上限</div>
            <div class="metric-value">
              {{ row.quota < 0 ? '无限' : '¥' + row.quota }}
            </div>
          </div>
          <div>
            <div class="metric-label">用户数</div>
            <div class="metric-value">{{ row.user_count || 0 }}</div>
          </div>
          <div>
            <div class="metric-label">API Key</div>
            <div class="metric-value">{{ row.key_count || 0 }}</div>
          </div>
          <div>
            <div class="metric-label">本月消耗</div>
            <div class="metric-value">¥{{ (row.month_usage || 0).toFixed(2) }}</div>
          </div>
        </div>

        <!-- Bottom: Progress bar -->
        <div v-if="row.quota > 0" class="org-progress">
          <div class="progress-bar">
            <div class="fill" :style="{
              width: Math.min(((row.month_usage || 0) / row.quota) * 100, 100) + '%',
              background: ((row.month_usage || 0) / row.quota) > 0.8 ? 'var(--color-danger)' : ((row.month_usage || 0) / row.quota) > 0.5 ? 'var(--color-warning)' : 'var(--color-primary)'
            }"></div>
          </div>
          <div class="progress-meta">
            <span class="progress-label">额度使用率</span>
            <span class="progress-pct">{{ (((row.month_usage || 0) / row.quota) * 100).toFixed(1) }}%</span>
          </div>
        </div>
      </div>

      <div v-if="!orgs.length && !loading" class="table-empty">
        暂无组织数据
      </div>
    </div>

    <!-- Add/Edit Dialog -->
    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑组织' : '添加组织'" width="500px" destroy-on-close class="dark-dialog">
      <el-form :model="form" label-position="top" class="dark-form">
        <el-form-item label="名称" :error="fieldErrors.name"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型" v-if="!editingId">
          <el-radio-group v-model="form.type">
            <el-radio value="internal">内部 (子公司/部门)</el-radio>
            <el-radio value="external">外部客户</el-radio>
          </el-radio-group>
          <div class="form-hint">仅作为分类标签便于管理，不影响功能和权限。两种类型的组织拥有相同的能力。</div>
        </el-form-item>
        <div class="form-grid">
          <el-form-item label="初始余额" v-if="!editingId">
            <el-input-number v-model="form.balance" :min="0" :precision="2" style="width:100%" />
          </el-form-item>
          <el-form-item label="额度上限">
            <el-input-number v-model="form.quota" :min="-1" :precision="2" style="width:100%" />
            <div class="form-hint">-1 表示无限制</div>
          </el-form-item>
          <el-form-item label="RPM 限制">
            <el-input-number v-model="form.rate_limit" :min="1" style="width:100%" />
          </el-form-item>
        </div>
        <el-form-item label="描述"><el-input v-model="form.description" type="textarea" :rows="2" /></el-form-item>

        <!-- 初始管理员（仅创建时显示） -->
        <template v-if="!editingId">
          <div class="divider-line">
            <span class="divider-text">初始管理员账号（可选）</span>
          </div>
          <div class="form-grid">
            <el-form-item label="管理员用户名" :error="fieldErrors.admin_username">
              <el-input v-model="form.admin_username" placeholder="留空则不创建" />
            </el-form-item>
            <el-form-item label="管理员邮箱" :error="fieldErrors.admin_email">
              <el-input v-model="form.admin_email" placeholder="创建管理员时必填" />
            </el-form-item>
            <el-form-item label="管理员密码" :error="fieldErrors.admin_password">
              <el-input v-model="form.admin_password" type="password" show-password placeholder="至少 8 位，含大小写+数字" />
              <div v-if="form.admin_password" class="pwd-rules">
                <span :class="['rule', form.admin_password.length >= 8 ? 'ok' : '']">≥8位</span>
                <span :class="['rule', /[A-Z]/.test(form.admin_password) ? 'ok' : '']">含大写</span>
                <span :class="['rule', /[a-z]/.test(form.admin_password) ? 'ok' : '']">含小写</span>
                <span :class="['rule', /[0-9]/.test(form.admin_password) ? 'ok' : '']">含数字</span>
              </div>
            </el-form-item>
          </div>
          <div class="form-hint" style="margin-top:-8px; margin-bottom:8px">
            填写后将自动创建一个「组织管理员」账号，该角色可管理组织内的成员和密钥分发
          </div>
        </template>
        <div v-if="formError" class="form-error-banner" role="alert">
          {{ formError }}
        </div>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="dialogVisible = false">取消</button>
        <button class="btn-primary" @click="handleSave" :disabled="saving">
          {{ saving ? '保存中...' : '保存' }}
        </button>
      </template>
    </el-dialog>

    <!-- 凭证展示弹窗 -->
    <el-dialog v-model="credVisible" title="组织创建成功" width="460px" :close-on-click-modal="false" destroy-on-close class="dark-dialog">
      <div class="cred-success-banner">
        组织「{{ createdOrgName }}」已创建成功，系统已赠送 ¥{{ giftedAmount.toFixed(2) }} 体验金。
      </div>
      <template v-if="createdCred.username">
        <div class="cred-warning-banner">
          请立即保存管理员密码，关闭后将无法再次查看。
        </div>
        <div class="cred-box">
          <div class="cred-row">
            <span class="cred-label">用户名</span>
            <div class="cred-value">
              <code>{{ createdCred.username }}</code>
              <button class="btn-ghost btn-icon" @click="copy(createdCred.username)">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>
              </button>
            </div>
          </div>
          <div class="cred-row">
            <span class="cred-label">邮箱</span>
            <div class="cred-value">
              <code>{{ createdCred.email }}</code>
              <button class="btn-ghost btn-icon" @click="copy(createdCred.email)">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>
              </button>
            </div>
          </div>
          <div class="cred-row">
            <span class="cred-label">密码</span>
            <div class="cred-value">
              <code>{{ createdCred.password }}</code>
              <button class="btn-ghost btn-icon" @click="copy(createdCred.password)">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>
              </button>
            </div>
          </div>
          <div class="cred-row">
            <span class="cred-label">角色</span>
            <span class="org-type-tag">组织管理员</span>
          </div>
        </div>
        <button class="btn-ghost" style="margin-top:10px; width:100%" @click="copyAll">
          复制全部凭证
        </button>
      </template>
      <template #footer>
        <button class="btn-primary" @click="credVisible = false">完成</button>
      </template>
    </el-dialog>

    <!-- Recharge Dialog -->
    <el-dialog v-model="rechargeVisible" title="组织充值" width="420px" destroy-on-close class="dark-dialog">
      <div class="recharge-info">
        <div class="recharge-org-label">组织</div>
        <div class="recharge-org-name">{{ rechargeOrg?.name }}</div>
        <div class="recharge-balance">
          当前余额: <span class="recharge-balance-val">¥{{ rechargeOrg?.balance?.toFixed(2) }}</span>
        </div>
      </div>
      <el-form label-position="top" class="dark-form">
        <el-form-item label="充值金额 (元)">
          <el-input-number v-model="rechargeAmount" :min="1" :precision="2" style="width:100%" size="large" />
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="rechargeRemark" placeholder="可选" /></el-form-item>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="rechargeVisible = false">取消</button>
        <button class="btn-primary" @click="handleRecharge" :disabled="saving">
          {{ saving ? '充值中...' : '确认充值' }}
        </button>
      </template>
    </el-dialog>

    <el-dialog v-model="adjustVisible" title="组织手工调账" width="500px" destroy-on-close class="dark-dialog">
      <div class="adjust-info">
        <div class="adjust-info-label">组织账户</div>
        <div class="adjust-info-name">{{ adjustOrg?.name }}</div>
        <div class="adjust-balance">
          当前组织余额: <span class="adjust-balance-val">¥{{ formatBalance(adjustOrg?.balance) }}</span>
        </div>
      </div>

      <el-form :model="adjustForm" label-position="top" class="dark-form">
        <div class="form-grid">
          <el-form-item label="业务类型">
            <DarkSelect
              v-model="adjustForm.biz_type"
              :options="bizTypeOptions"
              :filterable="false"
              style="width:100%"
              @change="handleAdjustBizTypeChange"
            />
          </el-form-item>
          <el-form-item label="调账方向">
            <DarkSelect
              v-model="adjustForm.direction"
              :options="directionOptions"
              :filterable="false"
              :disabled="adjustForm.biz_type === 'compensation'"
              style="width:100%"
            />
            <div v-if="adjustForm.biz_type === 'compensation'" class="form-hint">补偿入账固定为增加余额</div>
          </el-form-item>
        </div>
        <el-form-item label="金额 (元)">
          <el-input-number v-model="adjustForm.amount" :min="0.01" :precision="2" style="width:100%" />
        </el-form-item>
        <el-form-item label="原因">
          <el-input v-model="adjustForm.reason" type="textarea" :rows="3" placeholder="请填写原因，便于审计追踪" />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="adjustVisible = false">取消</button>
        <button class="btn-primary" @click="handleAdjust" :disabled="adjustSaving">
          {{ adjustSaving ? '提交中...' : '确认调账' }}
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getOrganizations, createOrganization, updateOrganization, deleteOrganization, rechargeOrganization, manualAdjustBalance, getApiErrorMessage } from '../api'
import { useUserStore } from '../stores/user'
import DarkSelect from '../components/DarkSelect.vue'

const userStore = useUserStore()
const orgs = ref([])
const loading = ref(false)
const dialogVisible = ref(false)
const rechargeVisible = ref(false)
const adjustVisible = ref(false)
const credVisible = ref(false)
const saving = ref(false)
const adjustSaving = ref(false)
const editingId = ref('')
const rechargeOrg = ref(null)
const adjustOrg = ref(null)
const rechargeAmount = ref(100)
const rechargeRemark = ref('')
const createdOrgName = ref('')
const giftedAmount = ref(0)
const formError = ref('')
const createdCred = reactive({ username: '', email: '', password: '' })
const adjustForm = reactive({ biz_type: 'adjustment', direction: 'credit', amount: 100, reason: '' })
const fieldErrors = reactive({ name: '', admin_username: '', admin_email: '', admin_password: '' })

const form = reactive({ name: '', type: 'internal', balance: 0, quota: -1, rate_limit: 300, description: '', admin_username: '', admin_email: '', admin_password: '' })

const bizTypeOptions = [
  { value: 'adjustment', label: '手工调账', desc: '适合人工修正、纠偏和扣减场景' },
  { value: 'compensation', label: '补偿入账', desc: '适合补发、赠送和售后补偿场景' },
]

const directionOptions = [
  { value: 'credit', label: '增加余额', desc: '向组织账户补充余额' },
  { value: 'debit', label: '扣减余额', desc: '从组织账户中扣减余额' },
]

async function load() { loading.value = true; try { orgs.value = await getOrganizations() } finally { loading.value = false } }

function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || '').trim())
}

function clearFormErrors() {
  formError.value = ''
  Object.keys(fieldErrors).forEach(key => { fieldErrors[key] = '' })
}

function setFormError(message, fields = []) {
  formError.value = message
  fields.forEach(field => { fieldErrors[field] = message })
}

function applySaveError(message) {
  const text = String(message || '保存失败，请检查后重试')
  clearFormErrors()
  formError.value = text
  if (text.includes('邮箱')) fieldErrors.admin_email = text
  else if (text.includes('用户名')) fieldErrors.admin_username = text
  else if (text.includes('组织名称') || text.includes('组织名') || text.includes('名称')) fieldErrors.name = text
  else if (text.includes('密码')) fieldErrors.admin_password = text
}

function showAdd() {
  editingId.value = ''
  clearFormErrors()
  Object.assign(form, { name: '', type: 'internal', balance: 0, quota: -1, rate_limit: 300, description: '', admin_username: '', admin_email: '', admin_password: '' })
  dialogVisible.value = true
}
function showEdit(row) {
  editingId.value = row.id
  clearFormErrors()
  Object.assign(form, { name: row.name, quota: row.quota, rate_limit: row.rate_limit, description: row.description || '' })
  dialogVisible.value = true
}

async function handleSave() {
  saving.value = true
  clearFormErrors()
  try {
    if (editingId.value) {
      await updateOrganization(
        editingId.value,
        { name: form.name, quota: form.quota, rate_limit: form.rate_limit, description: form.description },
        { suppressErrorMessage: true }
      )
      ElMessage.success('保存成功')
      dialogVisible.value = false
    } else {
      const payload = { ...form }
      const adminFields = [payload.admin_username, payload.admin_email, payload.admin_password].map(v => String(v || '').trim())
      if (adminFields.some(Boolean) && !adminFields.every(Boolean)) {
        const msg = '创建初始管理员需同时填写用户名、邮箱和密码'
        setFormError(msg, ['admin_username', 'admin_email', 'admin_password'])
        return ElMessage.warning(msg)
      }
      if (payload.admin_email && !isValidEmail(payload.admin_email)) {
        const msg = '请输入正确的管理员邮箱'
        setFormError(msg, ['admin_email'])
        return ElMessage.warning(msg)
      }
      if (!payload.admin_username) {
        delete payload.admin_username
        delete payload.admin_email
        delete payload.admin_password
      } else {
        payload.admin_username = payload.admin_username.trim()
        payload.admin_email = payload.admin_email.trim()
      }
      const res = await createOrganization(payload, { suppressErrorMessage: true })
      dialogVisible.value = false
      createdOrgName.value = res.org?.name || form.name
      giftedAmount.value = Number(res.gifted_amount || 0)
      if (res.admin_created) {
        createdCred.username = res.admin_username
        createdCred.email = payload.admin_email
        createdCred.password = form.admin_password
      } else {
        createdCred.username = ''
        createdCred.email = ''
        createdCred.password = ''
      }
      credVisible.value = true
    }
    load()
  } catch (error) {
    const msg = getApiErrorMessage(error, editingId.value ? '保存组织失败，请检查后重试' : '创建组织失败，请检查后重试')
    applySaveError(msg)
    ElMessage.error(msg)
  } finally { saving.value = false }
}

function copy(text) {
  navigator.clipboard.writeText(text)
  ElMessage.success('已复制')
}

function copyAll() {
  const text = `组织: ${createdOrgName.value}\n用户名: ${createdCred.username}\n邮箱: ${createdCred.email}\n密码: ${createdCred.password}\n角色: 组织管理员`
  navigator.clipboard.writeText(text)
  ElMessage.success('已复制全部凭证')
}

async function handleDelete(row) {
  await ElMessageBox.confirm(`确定删除组织「${row.name}」？`, '删除组织', { type: 'warning' })
  await deleteOrganization(row.id)
  ElMessage.success('已删除')
  load()
}

function showRecharge(row) { rechargeOrg.value = row; rechargeAmount.value = 100; rechargeRemark.value = ''; rechargeVisible.value = true }

async function handleRecharge() {
  saving.value = true
  try {
    await rechargeOrganization(rechargeOrg.value.id, rechargeAmount.value, rechargeRemark.value)
    ElMessage.success('充值成功')
    rechargeVisible.value = false
    load()
  } finally { saving.value = false }
}

function showAdjust(row) {
  adjustOrg.value = row
  Object.assign(adjustForm, { biz_type: 'adjustment', direction: 'credit', amount: 100, reason: '' })
  adjustVisible.value = true
}

function handleAdjustBizTypeChange(value) {
  if (value === 'compensation') adjustForm.direction = 'credit'
}

function formatBalance(value) {
  return Number(value || 0).toFixed(2)
}

async function handleAdjust() {
  if (!adjustOrg.value?.id) return
  if (!(Number(adjustForm.amount) > 0)) return ElMessage.warning('请输入大于 0 的调账金额')
  if (!adjustForm.reason.trim()) return ElMessage.warning('请填写调账原因')
  adjustSaving.value = true
  try {
    await manualAdjustBalance({
      object_type: 'org',
      target_id: adjustOrg.value.id,
      biz_type: adjustForm.biz_type,
      direction: adjustForm.biz_type === 'compensation' ? 'credit' : adjustForm.direction,
      amount: Number(adjustForm.amount),
      reason: adjustForm.reason.trim(),
    })
    ElMessage.success('组织余额调整成功')
    adjustVisible.value = false
    await load()
    await userStore.refreshBalance(true)
  } finally {
    adjustSaving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
/* ── Organizations — Card Grid Layout ── */

/* Org card top */
.org-card-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 18px;
}
.org-card-left {
  display: flex;
  align-items: center;
  gap: 14px;
}
.org-icon {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  font-size: 18px;
  flex-shrink: 0;
  background: var(--color-bg-secondary);
}

.org-name-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 2px;
}
.org-name {
  font-size: 16px;
  font-weight: 700;
  font-family: var(--font-sans);
  color: var(--color-text-primary);
}
.org-desc {
  font-size: 12px;
  color: var(--color-text-muted);
  margin-top: 2px;
}

/* Type tag */
.org-type-tag {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  background: var(--color-bg-secondary);
  color: var(--color-text-secondary);
}

/* Actions */
.org-card-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
  flex-shrink: 0;
}
/* Metrics grid */
.item-metrics {
  display: grid;
  gap: 0;
}
.item-metrics > div {
  padding: 10px 0;
  border-right: 1px solid var(--color-border-light);
  text-align: center;
}
.item-metrics > div:last-child { border-right: none; }
.metric-value.balance-danger { color: var(--color-danger); }

/* Progress section */
.org-progress {
  margin-top: 16px;
}
.progress-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 6px;
}
.progress-label {
  font-size: 11px;
  color: var(--color-text-muted);
}
.progress-pct {
  font-size: 11px;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
}

/* Buttons */
.btn-primary {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 0 16px; height: 34px;
  background: var(--color-primary);
  color: #fff; font-weight: 600; font-size: 13px;
  border: none; border-radius: 6px; cursor: pointer;
  font-family: var(--font-sans);
  transition: opacity var(--transition-fast);
}
.btn-primary:hover { opacity: 0.9; }
.btn-primary:disabled { opacity: 0.4; cursor: not-allowed; }

.btn-ghost {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 0 12px; height: 30px;
  background: #fff;
  color: var(--color-text-secondary); font-size: 12px; font-weight: 500;
  border: 1px solid var(--color-border);
  border-radius: 6px; cursor: pointer;
  transition: all var(--transition-fast);
  font-family: var(--font-sans);
}
.btn-ghost:hover { border-color: var(--color-primary); color: var(--color-primary); }
.btn-icon { padding: 0 6px; min-width: 30px; justify-content: center; }

/* Form */
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; align-items: start; }
.form-grid :deep(.el-input__wrapper) { height: 40px !important; }
.form-grid :deep(.el-input__inner) { height: 40px !important; }
.form-hint { font-size: 11px; color: var(--color-text-muted); margin-top: 4px; }
.form-error-banner {
  margin-top: 10px;
  padding: 10px 12px;
  border: 1px solid rgba(220, 38, 38, 0.22);
  border-radius: 8px;
  background: rgba(220, 38, 38, 0.06);
  color: var(--color-danger);
  font-size: 13px;
  line-height: 1.5;
}

.divider-line {
  display: flex; align-items: center; margin: 16px 0;
  border-top: 1px solid var(--color-border);
  padding-top: 16px;
}
.divider-text { font-size: 12px; color: var(--color-text-muted); font-weight: 500; }

/* Credential box */
.cred-success-banner {
  padding: 12px 16px; border-radius: 8px; margin-bottom: 14px;
  background: #ecfdf5; border: 1px solid #d1fae5;
  color: var(--color-success); font-size: 13px;
}
.cred-warning-banner {
  padding: 12px 16px; border-radius: 8px; margin-bottom: 14px;
  background: #fffbeb; border: 1px solid #fef3c7;
  color: var(--color-warning); font-size: 13px;
}
.cred-box {
  background: var(--color-bg-secondary); border: 1px solid var(--color-border); border-radius: 10px;
  padding: 16px; display: flex; flex-direction: column; gap: 12px;
}
.cred-row { display: flex; justify-content: space-between; align-items: center; }
.cred-label { font-size: 12.5px; color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.04em; font-family: var(--font-mono); }
.cred-value { display: flex; align-items: center; gap: 8px; }
.cred-value code { font-size: 14px; font-weight: 600; color: var(--color-text-primary); font-family: var(--font-mono); }

/* Recharge */
.recharge-info { margin-bottom: 20px; }
.recharge-org-label { font-size: 12.5px; color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
.recharge-org-name { font-size: 18px; font-weight: 700; margin-top: 4px; color: var(--color-text-primary); font-family: var(--font-sans); }
.recharge-balance { font-size: 13px; color: var(--color-text-muted); margin-top: 4px; }
.recharge-balance-val { font-weight: 600; color: var(--color-text-primary); }

.adjust-info {
  margin-bottom: 16px;
  padding: 14px 16px;
  border-radius: 10px;
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border);
}
.adjust-info-label {
  font-size: 12px;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
  font-family: var(--font-mono);
}
.adjust-info-name {
  margin-top: 4px;
  font-size: 18px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.adjust-balance {
  margin-top: 8px;
  font-size: 13px;
  color: var(--color-text-secondary);
}
.adjust-balance-val {
  font-weight: 700;
  color: var(--color-text-primary);
}

@media (max-width: 768px) {
  .org-card-top { flex-direction: column; gap: 12px; }
  .org-card-actions { align-self: flex-end; }
  .item-card .item-metrics { grid-template-columns: repeat(3, 1fr) !important; }
}
.pwd-rules { display: flex; gap: 4px; margin-top: 6px; }
.rule {
  font-size: 10px; padding: 1px 6px; border-radius: 3px;
  background: var(--color-bg-page); color: var(--color-text-muted);
  border: 1px solid var(--color-border-light);
  font-family: var(--font-mono); transition: all var(--transition-fast);
}
.rule.ok { background: #ecfdf5; color: #059669; border-color: #d1fae5; }
</style>
