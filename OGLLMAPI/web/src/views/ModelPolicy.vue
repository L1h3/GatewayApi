<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">{{ tr('模型权限') }}</h2>
        <p class="page-desc">{{ tr('勾选组织内成员可使用的模型，也可给个别成员额外开放其他模型') }}</p>
      </div>
      <DarkSelect
        v-if="isSuperAdmin"
        v-model="orgId"
        :options="orgOptions"
        style="width: 220px"
        @change="load"
      />
    </div>

    <div v-if="loading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载模型权限">
      <el-skeleton :rows="10" animated />
    </div>
    <div v-else>
      <!-- 组织可用模型 -->
      <div class="content-card" style="margin-bottom: 20px">
        <div class="card-header">
          <h3>{{ tr('组织可用模型') }}</h3>
          <span class="policy-hint">{{ tr('对本组织所有普通成员生效，管理员不受限') }}</span>
        </div>
        <div class="card-body-pad">
          <div class="model-toolbar">
            <div class="cat-chips">
              <button
                v-for="c in categoryChips"
                :key="c.value"
                :class="['cat-chip', { active: categoryFilter === c.value }]"
                type="button"
                @click="categoryFilter = c.value"
              >{{ c.label }}</button>
            </div>
            <div class="toolbar-right">
              <button class="btn-select-all" type="button" @click="selectAll">
                {{ tr('全选') }}
              </button>
              <button class="btn-select-none" type="button" @click="allowedIds = []">
                {{ tr('清空') }}
              </button>
              <span class="picked-count">{{ tr('已选') }} {{ allowedIds.length }} / {{ allModels.length }}</span>
            </div>
          </div>

          <div v-if="!allModels.length" class="empty-state" style="padding: 24px">
            <div class="empty-text">{{ tr('暂无已发布模型') }}</div>
          </div>
          <div v-else-if="!filteredModels.length" class="empty-state" style="padding: 24px">
            <div class="empty-text">{{ tr('该分类下暂无模型') }}</div>
          </div>

          <div v-else class="model-grid">
            <label v-for="m in filteredModels" :key="m.model_id" class="model-check">
              <input
                type="checkbox"
                :checked="allowedIds.includes(m.model_id)"
                @change="togglePicked(m.model_id)"
              />
              <span class="model-name">{{ m.model_id }}</span>
              <span class="model-cat">{{ categoryLabel(m.category) }}</span>
              <span class="model-price">¥{{ fmtPrice(m.input_price) }}/1M</span>
            </label>
          </div>

          <div class="save-row">
            <button class="btn-save" type="button" :disabled="savingPolicy" @click="savePolicy">
              {{ savingPolicy ? tr('保存中…') : tr('保存策略') }}
            </button>
          </div>
        </div>
      </div>

      <!-- 成员额外开放 -->
      <div class="content-card">
        <div class="card-header">
          <h3>{{ tr('成员额外开放') }}</h3>
          <span class="policy-hint">{{ tr('在组织可用模型之外，给个别成员额外开放；已在上方勾选的模型无需重复添加') }}</span>
        </div>
        <div class="card-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>{{ tr('成员') }}</th>
                <th>{{ tr('角色') }}</th>
                <th>{{ tr('额外开放模型') }}</th>
                <th class="right">{{ tr('操作') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in members" :key="row.user_id" class="data-row">
                <td><strong>{{ row.username }}</strong></td>
                <td>{{ roleLabel(row.role) }}</td>
                <td>
                  <span v-if="!trueExtras(row).length" class="muted">{{ tr('无') }}</span>
                  <span v-else class="extra-chips">
                    <span v-for="mid in trueExtras(row)" :key="mid" class="chip">{{ mid }}</span>
                  </span>
                </td>
                <td class="right">
                  <button class="btn-edit" type="button" @click="openMemberEditor(row)">{{ tr('编辑') }}</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 成员额外开放编辑弹层 -->
    <div v-if="editingMember" class="modal-mask" @click.self="closeMemberEditor">
      <div class="modal-box">
        <div class="modal-head">
          <h3>{{ tr('额外开放') }} · {{ editingMember.username }}</h3>
          <button class="modal-close" type="button" @click="closeMemberEditor">✕</button>
        </div>
        <p class="modal-hint">
          {{ tr('已勾选且置灰的是组织全员可见模型，不属于额外开放；只有新勾选的才会加到该成员名下') }}
        </p>
        <div class="modal-models">
          <label
            v-for="m in allModels"
            :key="m.model_id"
            :class="['model-check', { locked: baselineSet.has(m.model_id) }]"
          >
            <input
              type="checkbox"
              :checked="editingIds.has(m.model_id)"
              :disabled="baselineSet.has(m.model_id)"
              @change="toggleEditing(m.model_id)"
            />
            <span class="model-name">{{ m.model_id }}</span>
            <span v-if="baselineSet.has(m.model_id)" class="tag-all">{{ tr('全员') }}</span>
            <span class="model-cat">{{ categoryLabel(m.category) }}</span>
            <span class="model-price">¥{{ fmtPrice(m.input_price) }}/1M</span>
          </label>
        </div>
        <div class="save-row">
          <button class="btn-ghost" type="button" @click="closeMemberEditor">{{ tr('取消') }}</button>
          <button class="btn-save" type="button" :disabled="savingMember" @click="saveMember">
            {{ savingMember ? tr('保存中…') : tr('保存') }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'

import { ElMessage } from 'element-plus'
import DarkSelect from '../components/DarkSelect.vue'
import { getModelPolicy, updateModelPolicy, updateMemberModelExtra, getOrganizations } from '../api'
import { useUserStore } from '../stores/user'
import { tt } from '../i18n/runtime'

const tr = text => tt(text)
const userStore = useUserStore()
const isSuperAdmin = computed(() => userStore.isSuperAdmin)

const loading = ref(false)
const orgId = ref('')
const orgOptions = ref([])
const allowedIds = ref([])
const allModels = ref([])
const members = ref([])
const categoryFilter = ref('all')
const savingPolicy = ref(false)
const savingMember = ref(false)
const editingMember = ref(null)
const editingIds = ref(new Set())

// 组织基线 = 加载时后端返回的 allowed_model_ids（mode=all 时视为全部）
const baselineSet = ref(new Set())

const categoryChips = computed(() => {
  const cats = [...new Set(allModels.value.map(m => m.category || 'chat'))]
  return [{ value: 'all', label: tr('全部') }, ...cats.map(c => ({ value: c, label: categoryLabel(c) }))]
})
const filteredModels = computed(() => {
  if (categoryFilter.value === 'all') return allModels.value
  return allModels.value.filter(m => (m.category || 'chat') === categoryFilter.value)
})

// 展示"真正额外"的：剔除基线内模型
function trueExtras(row) {
  const extras = row.model_allow_extra || []
  return extras.filter(id => !baselineSet.value.has(id))
}

function fmtPrice(v) {
  return Number(v || 0).toFixed(2)
}
function categoryLabel(c) {
  return { chat: tr('对话'), embedding: tr('向量'), image: tr('图像'), video: tr('视频'), audio: tr('音频'), rerank: tr('重排序') }[c] || c
}
function roleLabel(r) {
  return { admin: tr('组织管理员'), org_admin: tr('组织管理员'), user: tr('成员') }[r] || r
}

function togglePicked(modelId) {
  const list = [...allowedIds.value]
  const idx = list.indexOf(modelId)
  if (idx >= 0) list.splice(idx, 1)
  else list.push(modelId)
  allowedIds.value = list
}
function selectAll() {
  allowedIds.value = allModels.value.map(m => m.model_id)
}
function toggleEditing(modelId) {
  const next = new Set(editingIds.value)
  if (next.has(modelId)) next.delete(modelId)
  else next.add(modelId)
  editingIds.value = next
}

async function load() {
  if (!orgId.value && isSuperAdmin.value) return
  loading.value = true
  try {
    const params = isSuperAdmin.value ? { org_id: orgId.value } : {}
    const data = await getModelPolicy(params)
    allModels.value = data.all_models || []
    members.value = data.members || []
    const allIds = allModels.value.map(m => m.model_id)
    if ((data.mode || 'all') === 'all') {
      // 全部可见：全部勾选，基线即全量
      allowedIds.value = [...allIds]
      baselineSet.value = new Set(allIds)
    } else {
      allowedIds.value = data.allowed_model_ids || []
      baselineSet.value = new Set(allowedIds.value)
    }
  } catch (e) {
    ElMessage.error(e.response?.data?.error?.message || e.message || tr('加载失败'))
  } finally {
    loading.value = false
  }
}

async function savePolicy() {
  savingPolicy.value = true
  try {
    const params = isSuperAdmin.value ? { org_id: orgId.value } : {}
    // 全选 = 全部模型可见（含未来新增）；部分选择 = 固定白名单
    const isAll = allModels.value.length > 0 && allowedIds.value.length >= allModels.value.length
    const data = await updateModelPolicy(
      { mode: isAll ? 'all' : 'custom', allowed_model_ids: allowedIds.value },
      params,
    )
    if ((data.mode || 'all') === 'all') {
      allowedIds.value = allModels.value.map(m => m.model_id)
      baselineSet.value = new Set(allModels.value.map(m => m.model_id))
    } else {
      allowedIds.value = data.allowed_model_ids || []
      baselineSet.value = new Set(allowedIds.value)
    }
    ElMessage.success(tr('策略已保存，对组织成员即时生效'))
  } catch (e) {
    ElMessage.error(e.response?.data?.error?.message || e.message || tr('保存失败'))
  } finally {
    savingPolicy.value = false
  }
}

function openMemberEditor(row) {
  editingMember.value = row
  // 回填：基线内全员可见（勾选+置灰）+ 该成员已有额外模型
  const next = new Set(row.model_allow_extra || [])
  baselineSet.value.forEach(id => next.add(id))
  editingIds.value = next
}
function closeMemberEditor() {
  editingMember.value = null
}

async function saveMember() {
  savingMember.value = true
  try {
    const params = isSuperAdmin.value ? { org_id: orgId.value } : {}
    // 只提交基线之外的勾选项（后端也会再剔除一次）
    const extra = [...editingIds.value].filter(id => !baselineSet.value.has(id))
    const data = await updateMemberModelExtra(editingMember.value.user_id, { model_ids: extra }, params)
    const row = members.value.find(m => m.user_id === data.user_id)
    if (row) row.model_allow_extra = data.model_allow_extra
    ElMessage.success(tr('已保存'))
    closeMemberEditor()
  } catch (e) {
    ElMessage.error(e.response?.data?.error?.message || e.message || tr('保存失败'))
  } finally {
    savingMember.value = false
  }
}

onMounted(async () => {
  if (isSuperAdmin.value) {
    try {
      const orgs = await getOrganizations()
      orgOptions.value = (orgs || []).map(o => ({ value: o.id, label: o.name }))
      if (orgOptions.value.length) {
        orgId.value = orgOptions.value[0].value
        await load()
      }
    } catch (e) {
      ElMessage.error(tr('组织列表加载失败'))
    }
  } else {
    await load()
  }
})
</script>

<style scoped>
.dark-page { min-height: 100%; }
.policy-hint { font-size: 12px; color: var(--color-text-muted); }
.model-toolbar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  margin-bottom: 14px; flex-wrap: wrap;
}
.cat-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.cat-chip {
  border: 1px solid var(--color-border-light, #e5e7eb); background: #fff;
  color: #666; font-size: 12px; padding: 4px 12px; border-radius: 14px; cursor: pointer;
}
.cat-chip:hover { color: #7c3aed; border-color: #c4b5fd; }
.cat-chip.active { background: #7c3aed; border-color: #7c3aed; color: #fff; }
.toolbar-right { display: flex; align-items: center; gap: 8px; }
.btn-select-all, .btn-select-none {
  border: 1px solid var(--color-border-light, #e5e7eb); background: #fff;
  color: #555; font-size: 12px; padding: 4px 14px; border-radius: 8px; cursor: pointer;
}
.btn-select-all:hover, .btn-select-none:hover { color: #7c3aed; border-color: #c4b5fd; }
.picked-count { font-size: 12px; color: var(--color-text-muted); }
.model-grid, .modal-models {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 8px; max-height: 420px; overflow-y: auto; padding-right: 4px;
}
.model-check {
  display: flex; align-items: center; gap: 8px;
  border: 1px solid var(--color-border-light, #e5e7eb); border-radius: 8px;
  padding: 7px 10px; font-size: 12px; cursor: pointer;
}
.model-check:hover { border-color: #7c3aed; }
.model-check.locked { background: #fafafa; cursor: default; }
.model-check input { accent-color: #7c3aed; }
.model-check input:disabled { cursor: default; }
.model-name { font-weight: 600; color: var(--color-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.model-cat { color: var(--color-text-muted); flex-shrink: 0; }
.model-price { color: #059669; flex-shrink: 0; margin-left: auto; }
.tag-all {
  flex-shrink: 0; background: #f5f3ff; color: #7c3aed;
  font-size: 10px; padding: 1px 6px; border-radius: 8px;
}
.save-row { display: flex; justify-content: flex-end; gap: 10px; margin-top: 16px; }
.btn-save {
  border: none; background: #7c3aed; color: #fff; font-size: 13px;
  padding: 7px 18px; border-radius: 8px; cursor: pointer;
}
.btn-save:hover { background: #6d28d9; }
.btn-save:disabled { opacity: 0.6; cursor: not-allowed; }
.btn-ghost {
  border: 1px solid var(--color-border-light, #e5e7eb); background: #fff;
  color: #666; font-size: 13px; padding: 6px 16px; border-radius: 8px; cursor: pointer;
}
.btn-edit {
  border: none; background: transparent; color: #7c3aed; font-size: 12px; cursor: pointer;
}
.btn-edit:hover { text-decoration: underline; }
.muted { color: var(--color-text-muted); font-size: 12px; }
.extra-chips { display: flex; flex-wrap: wrap; gap: 4px; }
.chip {
  background: #f5f3ff; color: #6d28d9; font-size: 11px;
  padding: 2px 8px; border-radius: 10px;
}
.modal-mask {
  position: fixed; inset: 0; background: rgba(15, 15, 20, 0.45);
  display: flex; align-items: center; justify-content: center; z-index: 100;
}
.modal-box {
  width: min(720px, 92vw); max-height: 84vh; overflow-y: auto;
  background: #fff; border-radius: 14px; padding: 20px 22px;
}
.modal-head { display: flex; align-items: center; justify-content: space-between; }
.modal-head h3 { margin: 0; font-size: 15px; }
.modal-close { border: none; background: transparent; font-size: 14px; cursor: pointer; color: #999; }
.modal-hint { font-size: 12px; color: var(--color-text-muted); margin: 8px 0 14px; }
</style>
