<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">{{ tr('用户管理', 'Users') }}</h2>
        <p class="page-desc">
          {{
            userStore.isSuperAdmin
              ? tr('管理所有用户账号与权限', 'Manage all user accounts and permissions')
              : tr('管理本组织内的用户账号', 'Manage users in this organization')
          }}
        </p>
      </div>
      <div class="user-toolbar">
        <div class="filter-shell filter-shell-search">
          <el-input
            v-model.trim="search"
            class="filter-component user-search"
            :placeholder="tr('搜索用户', 'Search users')"
            clearable
          />
        </div>
        <div class="filter-shell filter-shell-date">
          <el-date-picker
            v-model="createdDate"
            class="filter-component created-date-picker"
            type="date"
            :placeholder="tr('日期', 'Date')"
            format="YYYY/MM/DD"
            value-format="YYYY-MM-DD"
            clearable
          />
        </div>
        <div v-if="userStore.isSuperAdmin" class="filter-shell filter-shell-org">
          <el-select
            v-model="filterOrgId"
            class="filter-component org-filter-select"
            :placeholder="tr('全部组织', 'All Organizations')"
            @change="handleOrgFilterChange"
          >
            <el-option
              v-for="option in orgFilterOptions"
              :key="option.value || 'all'"
              :label="option.label"
              :value="option.value"
            />
          </el-select>
        </div>
        <button class="filter-shell filter-action btn-primary add-user-btn" @click="showAdd">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          {{ tr('添加用户', 'Add User') }}
        </button>
      </div>
    </div>

    <!-- Native Table -->
    <div class="table-card">
      <TableSkeleton v-if="loading" :rows="6" :columns="[2, 1, 1, 1, 1, 1.2, 1.4]" />
      <table v-else :class="['data-table', 'users-table', userStore.isSuperAdmin ? 'is-super-admin' : 'is-org-admin']">
        <colgroup v-if="userStore.isSuperAdmin">
          <col class="col-user" />
          <col class="col-role" />
          <col class="col-key" />
          <col class="col-balance" />
          <col class="col-status" />
          <col class="col-created" />
          <col class="col-actions" />
        </colgroup>
        <colgroup v-else>
          <col class="col-user" />
          <col class="col-role" />
          <col class="col-key" />
          <col class="col-status" />
          <col class="col-created" />
          <col class="col-actions" />
        </colgroup>
        <thead>
          <tr>
            <th>{{ tr('用户', 'User') }}</th>
            <th>{{ tr('角色', 'Role') }}</th>
            <th class="center">{{ tr('密钥状态', 'Key Status') }}</th>
            <th v-if="userStore.isSuperAdmin" class="right">{{ tr('余额', 'Balance') }}</th>
            <th class="center">{{ tr('状态', 'Status') }}</th>
            <th>{{ tr('创建时间', 'Create Time') }}</th>
            <th class="right">{{ tr('操作', 'Actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in users" :key="row.id" class="data-row">
            <!-- User cell -->
            <td>
              <div class="user-cell">
                <div class="user-main">
                  <div class="cell-name" :title="row.username">{{ row.username }}</div>
                  <div v-if="row.email" class="cell-sub user-email" :title="row.email">{{ row.email }}</div>
                </div>
              </div>
            </td>
            <!-- Role -->
            <td>
              <div class="role-cell">
                <span class="role-tag" :class="roleTagClass(row)">
                  {{ userRoleLabel(row) }}
                </span>
                <span
                  v-if="roleOrgLabel(row)"
                  class="role-org-name"
                  :class="{ missing: roleOrgMissing(row) }"
                  :title="roleOrgLabel(row)"
                >
                  {{ roleOrgLabel(row) }}
                </span>
                <span
                  v-if="roleDistributionLabel(row)"
                  class="role-meta role-distribution-name"
                  :title="roleDistributionLabel(row)"
                >
                  {{ roleDistributionLabel(row) }}
                </span>
              </div>
            </td>
            <td class="center">
              <span class="status-badge" :class="row.has_active_key ? 'active' : 'muted'">
                <span class="dot"></span>
                {{ keyStatusLabel(row.has_active_key) }}
              </span>
            </td>
            <!-- Balance -->
            <td v-if="userStore.isSuperAdmin" class="right">
              <template v-if="!row.org_id">
                <span class="cell-mono" :style="{ color: row.balance > 10 ? '#3b82f6' : row.balance > 0 ? '#f59e0b' : '#f43f5e' }">
                  ¥{{ row.balance.toFixed(2) }}
                </span>
              </template>
              <template v-else>
                <span class="cell-mono" :style="{ color: (row.org_balance || 0) > 10 ? '#3b82f6' : (row.org_balance || 0) > 0 ? '#f59e0b' : '#f43f5e' }">
                  ¥{{ (row.org_balance || 0).toFixed(2) }}
                </span>
                <div class="cell-muted" style="font-size:10px">{{ tr('组织余额', 'Org Balance') }}</div>
              </template>
            </td>
            <!-- Status -->
            <td class="center">
              <span class="status-badge" :class="row.is_active ? 'active' : 'muted'">
                <span class="dot"></span>
                {{ userStatusLabel(row.is_active) }}
              </span>
            </td>
            <!-- Created -->
            <td>
              <span class="cell-muted created-time" :title="formatServerDateTime(row.created_at)" style="font-family: 'JetBrains Mono', var(--font-mono); font-size: 12px">
                {{ formatServerDateTime(row.created_at) }}
              </span>
            </td>
            <!-- Actions -->
            <td class="right actions-cell">
              <template v-if="hasRowActions(row)">
                <div class="action-group">
                  <button v-if="canEdit(row)" class="btn-action" @click="showEdit(row)">{{ tr('编辑', 'Edit') }}</button>
                  <button v-if="canAdjust(row)" class="btn-action" @click="showAdjust(row)">{{ tr('调账', 'Adjust') }}</button>
                  <button v-if="canToggle(row)" class="btn-action" :class="row.is_active ? 'danger' : 'success'" @click="handleToggle(row)">
                    {{ row.is_active ? tr('禁用', 'Disable') : tr('启用', 'Enable') }}
                  </button>
                  <button v-if="canDelete(row)" class="btn-action danger" @click="handleDelete(row)">{{ tr('删除', 'Delete') }}</button>
                </div>
              </template>
              <span v-else class="cell-muted">-</span>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="!filteredUsers.length && !loading" class="table-empty">
        {{ search || createdDate ? tr('没有匹配的用户', 'No matching users') : tr('暂无用户数据', 'No users yet') }}
      </div>
      <div v-if="totalPages > 1" class="users-page-nav">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          :pager-count="7"
          layout="total, prev, pager, next"
          small
          @current-change="changePage"
        />
      </div>
    </div>

    <!-- Edit User Dialog -->
    <el-dialog v-model="editVisible" :title="tr('编辑用户', 'Edit User')" width="500px" class="dark-dialog">
      <el-form :model="editForm" label-position="top" class="dark-form">
        <el-form-item :label="tr('用户名', 'Username')">
          <el-input :value="editForm.username" disabled />
        </el-form-item>
        <div class="form-grid">
          <el-form-item :label="tr('邮箱', 'Email')">
            <el-input v-model="editForm.email" :placeholder="tr('必填，用于找回密码', 'Required for password recovery')" />
          </el-form-item>
          <el-form-item :label="tr('新密码', 'New Password')">
            <el-input v-model="editForm.password" type="password" show-password :placeholder="tr('留空则不修改', 'Leave blank to keep unchanged')" />
          </el-form-item>
        </div>
        <div class="form-grid">
          <el-form-item :label="tr('系统角色', 'System Role')">
            <DarkSelect :key="editForm.id + '_role'" v-model="editForm.role" :options="editRoleOptions" :disabled="!userStore.isSuperAdmin" style="width:100%" />
          </el-form-item>
          <el-form-item :label="tr('分销身份', 'Distribution Role')" v-if="userStore.isSuperAdmin">
            <DarkSelect :key="editForm.id + '_distribution_role'" v-model="editForm.distribution_role" :options="distributionRoleOptions" :filterable="false" style="width:100%" />
          </el-form-item>
        </div>
        <el-form-item :label="tr('所属组织', 'Organization')" v-if="userStore.isSuperAdmin">
          <DarkSelect :key="editForm.id + '_org'" v-model="editForm.org_id" :placeholder="tr('无 (独立用户)', 'None (Independent User)')" :options="orgSelectOptions" style="width:100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="editVisible = false">{{ tr('取消', 'Cancel') }}</button>
        <button class="btn-primary" @click="handleEdit" :disabled="saving">{{ saving ? tr('保存中...', 'Saving...') : tr('保存', 'Save') }}</button>
      </template>
    </el-dialog>

    <!-- Add User Dialog -->
    <el-dialog v-model="addVisible" :title="tr('添加用户', 'Add User')" width="480px" destroy-on-close class="dark-dialog">
      <el-form :model="form" label-position="top" class="dark-form compact-form">
        <el-form-item :label="tr('用户名', 'Username')">
          <el-input v-model="form.username" :placeholder="tr('登录用户名', 'Login username')" />
        </el-form-item>
        <el-form-item :label="tr('密码', 'Password')">
          <el-input v-model="form.password" type="password" show-password :placeholder="tr('至少 8 位，含大小写+数字', 'At least 8 chars with upper, lower, and number')" />
          <div class="pwd-rules">
            <span :class="['rule', form.password.length >= 8 ? 'ok' : '']">{{ tr('≥8位', '>=8 chars') }}</span>
            <span :class="['rule', /[A-Z]/.test(form.password) ? 'ok' : '']">{{ tr('大写', 'Upper') }}</span>
            <span :class="['rule', /[a-z]/.test(form.password) ? 'ok' : '']">{{ tr('小写', 'Lower') }}</span>
            <span :class="['rule', /[0-9]/.test(form.password) ? 'ok' : '']">{{ tr('数字', 'Number') }}</span>
          </div>
        </el-form-item>
        <div class="form-grid">
          <el-form-item :label="tr('邮箱', 'Email')">
            <el-input v-model="form.email" :placeholder="tr('必填，用于找回密码', 'Required for password recovery')" />
          </el-form-item>
          <el-form-item :label="tr('系统角色', 'System Role')">
            <DarkSelect v-model="form.role" :options="roleOptions" style="width:100%" />
          </el-form-item>
        </div>
        <el-form-item :label="tr('分销身份', 'Distribution Role')" v-if="userStore.isSuperAdmin">
          <DarkSelect v-model="form.distribution_role" :options="distributionRoleOptions" :filterable="false" style="width:100%" />
        </el-form-item>
        <el-form-item :label="tr('所属组织', 'Organization')" v-if="userStore.isSuperAdmin">
          <DarkSelect v-model="form.org_id" :placeholder="tr('无 (独立用户)', 'None (Independent User)')" :options="orgSelectOptions" style="width:100%" />
        </el-form-item>
        <label v-if="userStore.isAdmin" class="create-key-option">
          <input v-model="form.create_api_key" type="checkbox" />
          <span>
            <strong>{{ tr('同时创建 API 密钥', 'Create API key too') }}</strong>
            <small>{{ tr('创建成功后只展示一次密钥，请复制后分发给用户。', 'The key is shown once after creation. Copy it before sharing with the user.') }}</small>
          </span>
        </label>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="addVisible = false">{{ tr('取消', 'Cancel') }}</button>
        <button class="btn-primary" @click="handleAdd" :disabled="saving">{{ saving ? tr('创建中...', 'Creating...') : tr('创建', 'Create') }}</button>
      </template>
    </el-dialog>

    <el-dialog v-model="createdKeyVisible" :title="tr('新用户 API 密钥', 'New User API Key')" width="560px" destroy-on-close class="dark-dialog">
      <div v-if="createdKeyInfo" class="created-key-preview">
        <div class="created-key-meta">
          <span class="created-key-user">{{ createdKeyInfo.username }}</span>
          <span class="created-key-name">{{ createdKeyInfo.name }}</span>
        </div>
        <div class="created-key-box">
          <code>{{ createdKeyInfo.key }}</code>
          <button class="btn-ghost" @click="copyCreatedKey">{{ tr('复制', 'Copy') }}</button>
        </div>
        <div class="created-key-note">{{ tr('密钥明文只在本次创建后展示，请现在保存或分发。', 'The plain key is only shown after this creation. Save or share it now.') }}</div>
      </div>
      <template #footer>
        <button class="btn-primary" @click="createdKeyVisible = false">{{ tr('完成', 'Done') }}</button>
      </template>
    </el-dialog>

    <el-dialog v-model="adjustVisible" :title="adjustMeta.object_type === 'org' ? tr('调整组织余额', 'Adjust Organization Balance') : tr('调整用户余额', 'Adjust User Balance')" width="500px" destroy-on-close class="dark-dialog">
      <div class="adjust-info">
        <div class="adjust-info-label">{{ adjustMeta.object_type === 'org' ? tr('组织账户', 'Organization Account') : tr('个人账户', 'Personal Account') }}</div>
        <div class="adjust-info-name">{{ adjustMeta.target_name }}</div>
        <div v-if="adjustMeta.related_user" class="adjust-info-sub">{{ tr('来源用户：', 'Source User: ') }}{{ adjustMeta.related_user }}</div>
        <div class="adjust-balance">
          {{ currentBalanceLabel(adjustMeta.object_type) }}
          <span class="adjust-balance-val">¥{{ formatBalance(adjustMeta.current_balance) }}</span>
        </div>
      </div>

      <div v-if="adjustMeta.related_user" class="adjust-note">
        {{ tr('该用户属于组织账户，系统会直接调整组织余额，而不是该用户的个人余额。', 'This user belongs to an organization account, so the organization balance will be adjusted instead of the user balance.') }}
      </div>

      <el-form :model="adjustForm" label-position="top" class="dark-form">
        <div class="form-grid">
          <el-form-item :label="tr('业务类型', 'Business Type')">
            <DarkSelect
              v-model="adjustForm.biz_type"
              :options="bizTypeOptions"
              :filterable="false"
              style="width:100%"
              @change="handleAdjustBizTypeChange"
            />
          </el-form-item>
          <el-form-item :label="tr('调账方向', 'Adjustment Direction')">
            <DarkSelect
              v-model="adjustForm.direction"
              :options="directionOptions"
              :filterable="false"
              :disabled="adjustForm.biz_type === 'compensation'"
              style="width:100%"
            />
            <div v-if="adjustForm.biz_type === 'compensation'" class="form-hint">{{ tr('补偿入账固定为增加余额', 'Compensation credits always increase the balance') }}</div>
          </el-form-item>
        </div>
        <el-form-item :label="tr('金额 (元)', 'Amount (CNY)')">
          <el-input-number v-model="adjustForm.amount" :min="0.01" :precision="2" style="width:100%" />
        </el-form-item>
        <el-form-item :label="tr('原因', 'Reason')">
          <el-input v-model="adjustForm.reason" type="textarea" :rows="3" :placeholder="tr('请填写原因，便于审计追踪', 'Enter a reason for audit tracking')" />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="adjustVisible = false">{{ tr('取消', 'Cancel') }}</button>
        <button class="btn-primary" @click="handleAdjust" :disabled="adjustSaving">
          {{ adjustSaving ? tr('提交中...', 'Submitting...') : tr('确认调账', 'Confirm Adjustment') }}
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getUsers, createUser, updateUser, toggleUser, deleteUser, getOrganizations, getKeys, manualAdjustBalance } from '../api'
import { useUserStore } from '../stores/user'
import DarkSelect from '../components/DarkSelect.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { formatServerDateTime } from '../utils/datetime'
import { canEditUserRow, canManageUserRow } from '../utils/user-permissions'
import { rowCreatedDateKey, userMatchesSearch } from '../utils/user-search'

const userStore = useUserStore()
const { locale } = useI18n()
const isZh = computed(() => locale.value === 'zh')
const allUsers = ref([])
const orgList = ref([])
const loading = ref(false)
const addVisible = ref(false)
const editVisible = ref(false)
const adjustVisible = ref(false)
const createdKeyVisible = ref(false)
const createdKeyInfo = ref(null)
const saving = ref(false)
const adjustSaving = ref(false)
const filterOrgId = ref('')
const search = ref('')
const createdDate = ref('')
const page = ref(1)
const pageSize = ref(20)
const form = reactive({ username: '', password: '', email: '', role: 'user', distribution_role: '', org_id: '', create_api_key: false })
const editForm = reactive({ id: '', username: '', email: '', password: '', role: 'user', distribution_role: '', org_id: '' })
const adjustForm = reactive({ object_type: 'user', target_id: '', biz_type: 'adjustment', direction: 'credit', amount: 100, reason: '' })
const adjustMeta = reactive({ object_type: 'user', target_name: '', related_user: '', current_balance: 0 })

function tr(zh, en) {
  return isZh.value ? zh : en
}

const orgFilterOptions = computed(() => [
  { value: '', label: tr('全部组织', 'All Organizations') },
  ...orgList.value.map(o => ({ value: o.id, label: o.name }))
])

const orgSelectOptions = computed(() => [
  { value: '', label: tr('无 (独立用户)', 'None (Independent User)') },
  ...orgList.value.map(o => ({ value: o.id, label: o.name }))
])

const roleOptions = computed(() => {
  const opts = [
    { value: 'user', label: tr('普通用户', 'User') },
  ]
  if (userStore.isSuperAdmin) {
    opts.push(
      { value: 'org_admin', label: tr('组织管理员', 'Organization Admin') },
      { value: 'super_admin', label: tr('超级管理员', 'Super Admin') },
    )
  }
  return opts
})

const editRoleOptions = computed(() => {
  if (userStore.isSuperAdmin || editForm.role !== 'org_admin') return roleOptions.value
  return [
    { value: 'org_admin', label: tr('组织管理员', 'Organization Admin') },
    ...roleOptions.value,
  ]
})

const distributionRoleOptions = computed(() => [
  { value: '', label: tr('无分销身份', 'No Distribution Role'), desc: tr('不能进入分销工作台', 'No access to the distribution workspace') },
  { value: 'sales_rep', label: tr('内部销售', 'Sales Rep'), desc: tr('绑定内部销售来源后查看自己的推广数据', 'View promotion data for an assigned internal sales source') },
  { value: 'channel_owner', label: tr('渠道负责人', 'Channel Owner'), desc: tr('绑定外部渠道后查看该渠道数据', 'View data for an assigned external channel') },
  { value: 'channel_admin', label: tr('渠道管理员', 'Channel Admin'), desc: tr('可查看所有外部渠道数据', 'View all external channel data') },
])

const bizTypeOptions = computed(() => [
  { value: 'adjustment', label: tr('手工调账', 'Manual Adjustment'), desc: tr('适合人工修正、纠偏和扣减场景', 'For manual corrections, offsets, and deductions') },
  { value: 'compensation', label: tr('补偿入账', 'Compensation Credit'), desc: tr('适合补发、赠送和售后补偿场景', 'For make-good credits, gifts, and after-sales compensation') },
])

const directionOptions = computed(() =>
  adjustForm.biz_type === 'compensation'
    ? [{ value: 'credit', label: tr('增加余额', 'Increase Balance'), desc: tr('补偿入账固定增加余额', 'Compensation credits always increase the balance') }]
    : [
        { value: 'credit', label: tr('增加余额', 'Increase Balance'), desc: tr('向账户补充余额', 'Add balance to the account') },
        { value: 'debit', label: tr('扣减余额', 'Deduct Balance'), desc: tr('从账户中扣减余额', 'Deduct balance from the account') },
      ]
)

const filteredUsers = computed(() => {
  const query = search.value
  const selectedDate = createdDate.value
  if (!query && !selectedDate) return allUsers.value
  return allUsers.value.filter(row => {
    if (query && !userMatchesSearch(row, query)) return false
    if (selectedDate && rowCreatedDateKey(row.created_at) !== selectedDate) return false
    return true
  })
})

const total = computed(() => filteredUsers.value.length)
const totalPages = computed(() => Math.ceil(total.value / pageSize.value) || 1)

const users = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredUsers.value.slice(start, start + pageSize.value)
})

watch([search, createdDate], () => {
  page.value = 1
})

watch(totalPages, nextTotalPages => {
  if (page.value > nextTotalPages) page.value = nextTotalPages
})

function roleLabel(role) {
  return {
    super_admin: tr('超级管理员', 'Super Admin'),
    org_admin: tr('组织管理员', 'Organization Admin'),
    user: tr('用户', 'User'),
  }[role] || role
}

function userRoleLabel(row) {
  if (row.role === 'super_admin') return tr('超级管理员', 'Super Admin')
  if (row.role === 'org_admin') return tr('组织管理员', 'Organization Admin')
  if (row.role === 'user' && row.org_id) return tr('组织用户', 'Organization User')
  if (row.role === 'user') return tr('独立用户', 'Independent User')
  return roleLabel(row.role)
}

function roleOrgLabel(row) {
  if (!row.org_id) {
    return row.role === 'org_admin' ? tr('未分配组织', 'No organization assigned') : ''
  }
  return row.org_name || tr('未命名组织', 'Unnamed Organization')
}

function roleOrgMissing(row) {
  return row.role === 'org_admin' && !row.org_id
}

function roleDistributionLabel(row) {
  const label = distributionRoleLabel(row.distribution_role)
  return label ? tr('分销：', 'Distribution: ') + label : ''
}

function roleTagClass(row) {
  if (row.role === 'super_admin') return 'role-purple'
  if (row.role === 'org_admin' || row.org_id) return 'role-blue'
  return 'role-gray'
}

function distributionRoleLabel(role) {
  if (!role) return ''
  return {
    sales_rep: tr('内部销售', 'Sales Rep'),
    channel_owner: tr('渠道负责人', 'Channel Owner'),
    channel_admin: tr('渠道管理员', 'Channel Admin'),
  }[role] || role
}

function keyStatusLabel(hasActiveKey) {
  return hasActiveKey ? tr('已配置', 'Configured') : tr('未配置', 'Not Configured')
}

function userStatusLabel(isActive) {
  return isActive ? tr('启用', 'Enable') : tr('禁用', 'Disable')
}

function currentBalanceLabel(objectType) {
  return objectType === 'org'
    ? tr('当前组织余额:', 'Current organization balance:')
    : tr('当前个人余额:', 'Current personal balance:')
}

function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || '').trim())
}

function canEdit(row) {
  return canEditUserRow(row, userStore.user, userStore.isSuperAdmin)
}

function canAdjust() {
  return userStore.isSuperAdmin
}

function canManage(row) {
  return canManageUserRow(row, userStore.user, userStore.isSuperAdmin)
}

function canToggle(row) {
  return canManage(row)
}

function canDelete(row) {
  return canManage(row)
}

function hasRowActions(row) {
  return canEdit(row) || canAdjust(row) || canToggle(row) || canDelete(row)
}

async function load() {
  loading.value = true
  try {
    const params = filterOrgId.value ? filterOrgId.value : undefined
    const rows = await getUsers(params)
    const needsKeyStatusFallback = userStore.isAdmin && rows.some(row => typeof row.has_active_key !== 'boolean')
    if (needsKeyStatusFallback) {
      try {
        const keys = await getKeys()
        const activeUserIds = new Set(keys.filter(k => k.is_active).map(k => k.user_id))
        allUsers.value = rows.map(row => ({ ...row, has_active_key: activeUserIds.has(row.id) }))
      } catch {
        allUsers.value = rows
      }
    } else {
      allUsers.value = rows
    }
    if (userStore.isSuperAdmin) {
      try { orgList.value = await getOrganizations() } catch(e) { console.warn("Operation failed:", e) }
    }
  } finally { loading.value = false }
}

function handleOrgFilterChange() {
  page.value = 1
  load()
}

function changePage(nextPage) {
  page.value = nextPage
}

function showAdd() {
  Object.assign(form, { username: '', password: '', email: '', role: 'user', distribution_role: '', org_id: '', create_api_key: false })
  // org_admin can only create regular users in their own org.
  if (userStore.isOrgAdmin && userStore.user?.org_id) {
    form.org_id = userStore.user.org_id
  }
  addVisible.value = true
}

async function handleAdd() {
  if (!form.username || !form.password || !form.email) return ElMessage.warning(tr('请填写用户名、邮箱和密码', 'Please enter username, email, and password'))
  if (!isValidEmail(form.email)) return ElMessage.warning(tr('请输入正确的邮箱地址', 'Please enter a valid email address'))
  saving.value = true
  try {
    const data = { ...form }
    if (!userStore.isSuperAdmin) delete data.distribution_role
    if (!data.org_id) delete data.org_id
    data.email = data.email.trim()
    const res = await createUser(data)
    addVisible.value = false
    await load()
    const giftedAmount = Number(res?.gifted_amount || 0)
    const createdKey = res?.created_api_key
    if (createdKey) {
      createdKeyInfo.value = {
        username: res.username,
        name: res.created_api_key_name || tr(`${res.username} 的密钥`, `${res.username}'s key`),
        key: createdKey,
      }
      createdKeyVisible.value = true
    }
    ElMessage.success(
      createdKey
        ? (giftedAmount > 0
            ? tr(`用户创建成功，已赠送 ¥${giftedAmount.toFixed(2)} 体验金，API 密钥已创建`, `User created. ¥${giftedAmount.toFixed(2)} trial credit granted. API key created.`)
            : tr('用户创建成功，API 密钥已创建', 'User created. API key created.'))
        : (giftedAmount > 0
            ? tr(`用户创建成功，已赠送 ¥${giftedAmount.toFixed(2)} 体验金，当前未配置密钥`, `User created. ¥${giftedAmount.toFixed(2)} trial credit granted. No key configured yet.`)
            : tr('用户创建成功，当前未配置密钥', 'User created. No key configured yet.'))
    )
  } finally { saving.value = false }
}

function copyCreatedKey() {
  if (!createdKeyInfo.value?.key) return
  navigator.clipboard.writeText(createdKeyInfo.value.key)
  ElMessage.success(tr('已复制到剪贴板', 'Copied to clipboard'))
}

function showEdit(row) {
  Object.assign(editForm, {
    id: row.id,
    username: row.username,
    email: row.email || '',
    password: '',
    role: row.role,
    distribution_role: row.distribution_role || '',
    org_id: row.org_id || '',
  })
  editVisible.value = true
}

function showAdjust(row) {
  const adjustOrg = Boolean(row.org_id)
  Object.assign(adjustForm, {
    object_type: adjustOrg ? 'org' : 'user',
    target_id: adjustOrg ? row.org_id : row.id,
    biz_type: 'adjustment',
    direction: 'credit',
    amount: 100,
    reason: '',
  })
  Object.assign(adjustMeta, {
    object_type: adjustOrg ? 'org' : 'user',
    target_name: adjustOrg ? (row.org_name || tr(`${row.username} 所属组织`, `${row.username}'s organization`)) : row.username,
    related_user: adjustOrg ? row.username : '',
    current_balance: Number(adjustOrg ? (row.org_balance || 0) : (row.balance || 0)),
  })
  adjustVisible.value = true
}

function handleAdjustBizTypeChange(value) {
  if (value === 'compensation') adjustForm.direction = 'credit'
}

async function handleEdit() {
  if (!editForm.email) return ElMessage.warning(tr('邮箱不能为空', 'Email is required'))
  if (!isValidEmail(editForm.email)) return ElMessage.warning(tr('请输入正确的邮箱地址', 'Please enter a valid email address'))
  saving.value = true
  try {
    const payload = {}
    payload.email = editForm.email.trim()
    if (editForm.password) payload.password = editForm.password
    payload.role = editForm.role
    if (userStore.isSuperAdmin) {
      payload.distribution_role = editForm.distribution_role || null
      payload.org_id = editForm.org_id || null
    }
    await updateUser(editForm.id, payload)
    ElMessage.success(tr('用户信息已更新', 'User information updated'))
    editVisible.value = false
    load()
  } finally { saving.value = false }
}

async function handleToggle(row) {
  await toggleUser(row.id)
  ElMessage.success(row.is_active ? tr('已禁用', 'Disabled') : tr('已启用', 'Enabled'))
  load()
}

async function handleDelete(row) {
  const keyWarning = row.has_active_key
    ? tr('该用户名下的 API Key 会同步失效，之后无法继续调用。', 'Active API keys under this user will be disabled and can no longer be used. ')
    : ''
  await ElMessageBox.confirm(
    tr(
      `确定删除用户“${row.username}”吗？${keyWarning}有历史记录的用户会做安全删除并从列表移除。`,
      `Delete user "${row.username}"? ${keyWarning}Users with history will be safely deleted and removed from the list.`
    ),
    tr('删除用户', 'Delete User'),
    {
      type: 'warning',
      confirmButtonText: tr('删除', 'Delete'),
      cancelButtonText: tr('取消', 'Cancel'),
    }
  )
  try {
    await deleteUser(row.id)
    ElMessage.success(tr('用户已删除', 'User deleted'))
    load()
  } catch (e) {
    const detail = e?.response?.data?.detail
    ElMessage.error(isZh.value && detail ? detail : tr('删除失败，请刷新后重试；若该用户存在历史数据，系统会自动保留历史记录并做安全删除', 'Delete failed. Refresh and try again. Users with historical data are retained safely and removed from the list.'))
  }
}

function formatBalance(value) {
  return Number(value || 0).toFixed(2)
}

async function handleAdjust() {
  if (!(Number(adjustForm.amount) > 0)) return ElMessage.warning(tr('请输入大于 0 的调账金额', 'Please enter an adjustment amount greater than 0'))
  if (!adjustForm.reason.trim()) return ElMessage.warning(tr('请填写调账原因', 'Please enter an adjustment reason'))
  adjustSaving.value = true
  try {
    await manualAdjustBalance({
      object_type: adjustForm.object_type,
      target_id: adjustForm.target_id,
      biz_type: adjustForm.biz_type,
      direction: adjustForm.biz_type === 'compensation' ? 'credit' : adjustForm.direction,
      amount: Number(adjustForm.amount),
      reason: adjustForm.reason.trim(),
    })
    ElMessage.success(tr('余额调整成功', 'Balance adjusted successfully'))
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
/* ── Users — Light ── */

.users-table {
  width: 100%;
  table-layout: fixed;
  min-width: 100%;
}
.table-card {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.users-table.is-super-admin .col-user { width: 22%; }
.users-table.is-super-admin .col-role { width: 14%; }
.users-table.is-super-admin .col-key { width: 10%; }
.users-table.is-super-admin .col-balance { width: 9%; }
.users-table.is-super-admin .col-status { width: 8%; }
.users-table.is-super-admin .col-created { width: 17%; }
.users-table.is-super-admin .col-actions { width: 20%; }
.users-table.is-org-admin .col-user { width: 22%; }
.users-table.is-org-admin .col-role { width: 17%; }
.users-table.is-org-admin .col-key { width: 12%; }
.users-table.is-org-admin .col-status { width: 12%; }
.users-table.is-org-admin .col-created { width: 15%; }
.users-table.is-org-admin .col-actions { width: 22%; }
.users-table th,
.users-table td {
  box-sizing: border-box;
  max-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.users-table thead th,
.users-table thead th.center,
.users-table thead th.right {
  height: 52px;
  padding-top: 0;
  padding-bottom: 0;
  text-align: center;
  vertical-align: middle;
  line-height: 1.2;
}
.users-table tbody td,
.users-table tbody td.center,
.users-table tbody td.right {
  text-align: center;
  vertical-align: middle;
}

.page-header {
  display: grid;
  grid-template-columns: minmax(220px, 1fr) auto;
  align-items: center;
  column-gap: 20px;
}
.page-header > div:first-child {
  min-width: 0;
}

.user-toolbar {
  --user-filter-height: 44px;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex: 0 0 auto;
  flex-wrap: nowrap;
}
.filter-shell {
  height: var(--user-filter-height) !important;
  min-height: var(--user-filter-height) !important;
  box-sizing: border-box;
  align-self: center;
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  transition: border-color 0.12s, box-shadow 0.12s;
}
.filter-shell:not(.filter-action):hover {
  border-color: var(--color-border-hover);
}
.filter-shell:not(.filter-action):focus-within {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgba(124, 58, 237, 0.08);
}
.filter-shell-search {
  width: 240px;
}
.filter-shell-date {
  width: 220px;
  --el-input-height: var(--user-filter-height);
}
.filter-shell-org {
  width: 160px;
}
.filter-component,
.filter-shell :deep(.filter-component) {
  width: 100% !important;
  height: 100% !important;
  flex: 1 1 auto;
  --el-component-size: calc(var(--user-filter-height) - 2px);
  --el-input-height: calc(var(--user-filter-height) - 2px);
}
.filter-shell :deep(.el-input__wrapper),
.filter-shell :deep(.el-select__wrapper) {
  width: 100%;
  height: 100% !important;
  min-height: 100% !important;
  padding-top: 0 !important;
  padding-bottom: 0 !important;
  border-radius: 0 !important;
  box-sizing: border-box;
  background: transparent !important;
  box-shadow: none !important;
}
.filter-shell :deep(.el-input__inner) {
  height: calc(var(--user-filter-height) - 2px) !important;
  min-height: calc(var(--user-filter-height) - 2px) !important;
  line-height: calc(var(--user-filter-height) - 2px) !important;
  color: var(--color-text-primary);
  font-size: 13px;
}
.filter-shell :deep(.el-input__prefix),
.filter-shell :deep(.el-input__suffix) {
  height: 100%;
  line-height: calc(var(--user-filter-height) - 2px);
  align-items: center;
}
.filter-shell :deep(.el-input__inner::placeholder),
.filter-shell :deep(.el-select__placeholder) {
  color: var(--color-text-muted);
}
.filter-shell :deep(.el-select__selected-item),
.filter-shell :deep(.el-select__placeholder) {
  font-size: 13px;
  line-height: calc(var(--user-filter-height) - 2px);
}
.filter-action {
  border: none;
  background: var(--color-primary);
  color: #fff;
}
.add-user-btn {
  padding: 0 18px !important;
  border-radius: 8px !important;
  height: var(--user-filter-height) !important;
  min-height: var(--user-filter-height) !important;
  line-height: 1 !important;
  justify-content: center;
  flex-shrink: 0;
}

/* User cell */
.user-cell {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-width: 0;
}
.user-main {
  min-width: 0;
  max-width: 100%;
  text-align: center;
}
.user-main .cell-name,
.user-email,
.created-time {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* Role tags */
.role-cell {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 4px;
}
.role-tag {
  display: inline-flex; align-items: center;
  max-width: 100%;
  padding: 2px 8px; border-radius: 4px;
  font-size: 11px; font-weight: 600;
  font-family: var(--font-mono);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.role-tag.role-purple { color: var(--color-primary); background: var(--sidebar-item-active-bg); }
.role-tag.role-blue { color: #2563eb; background: #eff6ff; }
.role-tag.role-gray { color: #64748b; background: #f1f5f9; }
.role-meta,
.role-org-name {
  display: block;
  max-width: 100%;
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.25;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.role-org-name.missing {
  color: #f59e0b;
}
.role-distribution-name {
  color: #2563eb;
  font-weight: 600;
}
/* Action button variants */
.actions-cell { overflow: hidden; }
.action-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  max-width: 100%;
  margin: 0 auto;
}
.action-group .btn-action {
  flex: 0 0 auto;
  justify-content: center;
  width: auto;
  min-width: 0;
  height: 30px;
  padding-left: 8px;
  padding-right: 8px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 12px;
}
.btn-action.success { color: #059669; }
.btn-action.success:hover { background: #ecfdf5; border-color: #d1fae5; }

/* Primary button (for dialogs) */
.btn-primary {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 0 16px; height: 34px;
  background: var(--color-primary);
  color: #fff; font-weight: 600; font-size: 13px;
  border: none; border-radius: 6px; cursor: pointer;
  font-family: var(--font-sans);
  transition: opacity 0.12s;
}
.btn-primary:hover { opacity: 0.9; }
.btn-primary:disabled { opacity: 0.4; cursor: not-allowed; }

.btn-ghost {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 0 12px; height: 30px; background: #fff;
  color: var(--color-text-secondary); font-size: 12px; font-weight: 500;
  border: 1px solid var(--color-border); border-radius: 6px; cursor: pointer;
  transition: all 0.12s; font-family: var(--font-sans);
}
.btn-ghost:hover { border-color: var(--color-primary); color: var(--color-primary); }

.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; align-items: start; }
.form-grid :deep(.el-input__wrapper) { height: 40px !important; }
.form-grid :deep(.el-input__inner) { height: 40px !important; }
.form-grid :deep(.ds-trigger) { height: 40px !important; padding: 0 10px !important; }
.form-hint { font-size: 11px; color: var(--color-text-muted); margin-top: 4px; }
.create-key-option {
  display: grid;
  grid-template-columns: 16px 1fr;
  gap: 8px;
  align-items: flex-start;
  margin: 2px 0 4px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-secondary);
  cursor: pointer;
}
.create-key-option input {
  width: 15px;
  height: 15px;
  margin-top: 2px;
  accent-color: var(--color-primary);
  cursor: pointer;
}
.create-key-option strong {
  display: block;
  color: var(--color-text-primary);
  font-size: 13px;
  line-height: 1.35;
}
.create-key-option small {
  display: block;
  margin-top: 2px;
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.35;
}
.created-key-preview {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.created-key-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.created-key-user {
  color: var(--color-text-primary);
  font-size: 14px;
  font-weight: 700;
}
.created-key-name {
  min-width: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.created-key-box {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
  padding: 10px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-secondary);
}
.created-key-box code {
  min-width: 0;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.created-key-note {
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
}
.users-page-nav {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-top: 2px;
  padding: 14px 16px 16px;
  border-top: 1px solid var(--color-border-light);
  background: linear-gradient(180deg, rgba(123, 92, 255, 0.03) 0%, rgba(123, 92, 255, 0) 100%);
}

@media (max-width: 768px) {
  .page-header { grid-template-columns: 1fr; row-gap: 12px; }
  .user-toolbar { justify-content: flex-start; width: 100%; flex-wrap: wrap; }
  .filter-shell-search { width: min(100%, 320px); }
  .filter-shell-date { width: min(100%, 220px); }
  .users-table { min-width: 920px; }
  .users-table.is-super-admin { min-width: 1340px; }
  .users-page-nav {
    justify-content: center;
    min-width: 920px;
    padding-left: 12px;
    padding-right: 12px;
  }
}
.compact-form :deep(.el-form-item) { margin-bottom: 16px; }
.compact-form :deep(.el-form-item__label) { padding-bottom: 4px; }

.pwd-rules { display: flex; gap: 4px; margin-top: 6px; }
.rule {
  font-size: 10px; padding: 1px 6px; border-radius: 3px;
  background: var(--color-bg-page); color: var(--color-text-muted);
  border: 1px solid var(--color-border-light);
  font-family: var(--font-mono); transition: all 0.15s;
}
.rule.ok { background: #ecfdf5; color: #059669; border-color: #d1fae5; }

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
.adjust-info-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--color-text-muted);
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
.adjust-note {
  margin-bottom: 16px;
  padding: 12px 14px;
  border-radius: 8px;
  background: #fffbeb;
  border: 1px solid #fef3c7;
  color: var(--color-warning);
  font-size: 12px;
}
</style>
