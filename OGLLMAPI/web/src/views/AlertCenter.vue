<template>
  <div class="alert-center">
    <div class="page-header">
      <div>
        <h2 class="page-title">告警中心</h2>
        <p class="page-desc">监控平台风险、规则触发与通知状态</p>
      </div>
    </div>

    <div class="top-tabs">
      <button
        v-for="tab in tabItems"
        :key="tab.key"
        :class="['top-tab', { active: activeTab === tab.key }]"
        @click="activeTab = tab.key"
      >
        <span class="tab-title">
          {{ tab.label }}
          <em v-if="tab.count !== null" class="tab-count">{{ tab.count }}</em>
        </span>
        <span class="tab-desc">{{ tab.desc }}</span>
      </button>
    </div>

    <section v-if="activeTab === 'alerts'" class="tab-panel">
      <div class="filter-row">
        <span
          v-for="filter in alertFilters"
          :key="filter.key"
          :class="['pill-tag', { active: alertFilter === filter.key }]"
          @click="alertFilter = filter.key"
        >
          {{ filter.label }}
          <em v-if="filter.count !== null" class="pill-count">{{ filter.count }}</em>
        </span>
      </div>

      <div class="alert-list">
        <div v-if="loading && !filteredAlerts.length" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载告警">
          <el-skeleton v-for="item in 4" :key="item" :rows="2" animated />
        </div>
        <div v-else-if="!filteredAlerts.length" class="empty-card">
          <div class="empty-title">暂无告警</div>
          <div class="empty-desc">当前没有需要处理的告警事件</div>
        </div>

        <div
          v-for="alert in filteredAlerts"
          :key="alert.id || (alert.resource_id + alert.type)"
          :class="['alert-card', alert.level]"
        >
          <div class="alert-main">
            <div class="alert-head">
              <span :class="['category-badge', alertCategoryKey(alert)]">{{ alertCategoryLabel(alert) }}</span>
              <span class="alert-title">{{ alert.title }}</span>
            </div>
            <div class="alert-detail">{{ alert.detail }}</div>
            <div class="meta-row">
              <span :class="['level-text', alert.level]">{{ alertLevelLabel(alert.level) }}</span>
              <span v-if="alert.time">{{ formatDateTime(alert.time) }}</span>
              <span v-else>等待下次检测</span>
            </div>
          </div>
          <div class="alert-actions">
            <button
              v-if="isChannelStatusAlert(alert)"
              class="btn-ghost"
              @click="handleReset(alert.resource_id, alert.resource_name)"
              :disabled="resetLoading[alert.resource_id]"
            >
              重置
            </button>
            <router-link v-else-if="isChannelBalanceAlert(alert)" to="/channels">
              <button class="btn-ghost">前往处理</button>
            </router-link>
            <router-link v-else-if="isOrgBalanceAlert(alert)" to="/organizations">
              <button class="btn-ghost">前往充值</button>
            </router-link>
            <router-link v-else-if="isUserBalanceAlert(alert)" to="/users">
              <button class="btn-ghost">前往调账</button>
            </router-link>
            <router-link v-else-if="isTaskAlert(alert)" to="/tasks">
              <button class="btn-ghost">前往任务中心</button>
            </router-link>
            <button class="btn-ghost" @click="showAlertDetail(alert)">详情</button>
          </div>
        </div>
      </div>
    </section>

    <section v-else-if="activeTab === 'monitoring'" class="tab-panel">
      <div class="filter-row">
        <span
          v-for="filter in monitorFilters"
          :key="filter.key"
          :class="['pill-tag', { active: monitorFilter === filter.key }]"
          @click="monitorFilter = filter.key"
        >
          {{ filter.label }}
        </span>
      </div>

      <div class="monitor-grid">
        <div v-for="item in filteredMonitorItems" :key="item.key" class="monitor-card">
          <div class="monitor-head">
            <span class="monitor-title">{{ item.title }}</span>
            <span :class="['status-badge', item.badge]">{{ item.status }}</span>
          </div>
          <div class="monitor-desc">{{ item.desc }}</div>
          <div class="monitor-source">{{ item.source }}</div>
        </div>
      </div>
    </section>

    <section v-else-if="activeTab === 'rules'" class="tab-panel">
      <div class="section-block balance-rules">
        <div class="section-head">
          <div>
            <div class="section-title">内置余额规则</div>
            <div class="section-desc">余额类告警按对象分别配置，避免供应商、组织和用户口径混在一起。</div>
          </div>
          <button class="btn-ghost" @click="handleSaveBalanceSettings" :disabled="settingsSaving">
            {{ settingsSaving ? '保存中...' : '保存余额规则' }}
          </button>
        </div>
        <div v-if="settingsLoading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载余额规则">
          <el-skeleton :rows="5" animated />
        </div>
        <div v-else class="balance-rule-grid">
          <div class="balance-rule-card">
            <div class="notice-head">
              <span class="notice-title">供应商余额</span>
              <span class="status-badge green">按渠道配置</span>
            </div>
            <div class="notice-desc">每个供应商的余额单位、维护方式和低余额阈值不同。</div>
            <div class="notice-meta">配置位置：供应商管理 > 账户余额监控。</div>
            <button class="btn-ghost inline-action" @click="router.push('/channels')">前往供应商管理</button>
          </div>

          <div class="balance-rule-card">
            <div class="notice-head">
              <span class="notice-title">组织余额</span>
              <div class="rule-toggle">
                <span :class="['status-badge', alertSettings.lowBalanceEnabled ? 'green' : 'muted']">
                  {{ alertSettings.lowBalanceEnabled ? '已启用' : '已停用' }}
                </span>
                <el-switch v-model="alertSettings.lowBalanceEnabled" size="small" />
              </div>
            </div>
            <div class="notice-desc">对所有启用组织生效，低于阈值后进入告警列表。</div>
            <label class="notice-field compact-field">
              <span>组织余额告警阈值</span>
              <div class="number-with-unit">
                <el-input-number
                  v-model="alertSettings.lowBalanceThreshold"
                  :disabled="!alertSettings.lowBalanceEnabled"
                  :min="0"
                  :step="10"
                  :precision="2"
                  class="number-input"
                  controls-position="right"
                />
                <span class="number-unit">元</span>
              </div>
            </label>
          </div>

          <div class="balance-rule-card">
            <div class="notice-head">
              <span class="notice-title">普通用户余额</span>
              <div class="rule-toggle">
                <span :class="['status-badge', alertSettings.userLowBalanceEnabled ? 'green' : 'muted']">
                  {{ alertSettings.userLowBalanceEnabled ? '已启用' : '已停用' }}
                </span>
                <el-switch v-model="alertSettings.userLowBalanceEnabled" size="small" />
              </div>
            </div>
            <div class="notice-desc">仅对未加入组织、有启用 API Key 且余额大于 0 的普通用户生效。</div>
            <label class="notice-field compact-field">
              <span>普通用户余额告警阈值</span>
              <div class="number-with-unit">
                <el-input-number
                  v-model="alertSettings.userLowBalanceThreshold"
                  :disabled="!alertSettings.userLowBalanceEnabled"
                  :min="0"
                  :step="10"
                  :precision="2"
                  class="number-input"
                  controls-position="right"
                />
                <span class="number-unit">元</span>
              </div>
            </label>
          </div>
        </div>
      </div>

      <div class="section-block">
        <div class="section-head">
          <div>
            <div class="section-title">自定义规则</div>
            <div class="section-desc">用于错误率、延迟、TTFT、请求数等调用统计指标。</div>
          </div>
        </div>
        <div class="rule-action-row">
          <div class="filter-row custom-rule-filters">
            <span
              v-for="filter in ruleFilters"
              :key="filter.key"
              :class="['pill-tag', { active: ruleFilter === filter.key }]"
              @click="ruleFilter = filter.key"
            >
              {{ filter.label }}
              <em v-if="filter.count !== null" class="pill-count">{{ filter.count }}</em>
            </span>
          </div>
          <button class="btn-primary" @click="showRuleDialog()">
            <el-icon><Plus /></el-icon>
            添加自定义规则
          </button>
        </div>
      </div>

      <div class="rule-list">
        <div v-if="rulesLoading && !filteredAlertRules.length" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载告警规则">
          <el-skeleton v-for="item in 4" :key="item" :rows="2" animated />
        </div>
        <div v-else-if="!filteredAlertRules.length" class="empty-card">
          <div class="empty-title">暂无规则</div>
          <div class="empty-desc">添加规则后，平台会按时间窗口自动评估并触发告警</div>
          <div v-if="!alertRules.length" class="empty-actions">
            <button class="btn-primary" @click="handleCreateRecommendedRules" :disabled="recommendedLoading">
              {{ recommendedLoading ? '生成中...' : '生成推荐规则' }}
            </button>
            <button class="btn-ghost" @click="showRuleDialog()">手动添加</button>
          </div>
        </div>

        <div v-for="rule in filteredAlertRules" :key="rule.id" class="rule-card">
          <div class="rule-main">
            <div class="rule-head">
              <span class="rule-name">{{ rule.name }}</span>
              <span :class="['status-badge', rule.is_active ? 'green' : 'muted']">
                {{ rule.is_active ? '已启用' : '已停用' }}
              </span>
            </div>
            <div class="rule-desc">
              {{ formatRuleScope(rule) }} · {{ formatRuleCondition(rule) }} · {{ rule.window_minutes }}分钟窗口
            </div>
            <div class="meta-row">
              <span>{{ metricLabels[rule.metric] || rule.metric }}</span>
              <span>{{ rule.last_triggered_at ? formatDateTime(rule.last_triggered_at) : '从未触发' }}</span>
            </div>
          </div>
          <div class="rule-actions">
            <el-switch
              v-model="rule.is_active"
              size="small"
              @change="val => handleToggleRule(rule, val)"
            />
            <button class="btn-ghost" @click="showRuleDialog(rule)">编辑</button>
            <button class="btn-ghost btn-danger" @click="handleDeleteRule(rule)">删除</button>
          </div>
        </div>
      </div>
    </section>

    <section v-else class="tab-panel">
      <div v-if="settingsLoading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载通知设置">
        <el-skeleton :rows="6" animated />
      </div>
      <div v-else class="notice-grid">
        <div class="notice-card">
          <div class="notice-head">
            <span class="notice-title">通知渠道</span>
            <span :class="['status-badge', alertSettings.webhookUrl ? 'green' : 'muted']">
              {{ alertSettings.webhookUrl ? '已配置' : '未配置' }}
            </span>
          </div>
          <div class="notice-desc">告警触发后，会发送到这里配置的群机器人。</div>
          <div class="notice-meta">支持钉钉、飞书、企业微信机器人</div>
          <div class="notice-form">
            <label class="notice-field">
              <span>通知平台</span>
              <DarkSelect
                v-model="alertSettings.webhookType"
                :options="webhookTypeOptions"
                :filterable="false"
                style="width:100%"
              />
            </label>
            <label class="notice-field wide">
              <span>Webhook URL</span>
              <el-input
                v-model="alertSettings.webhookUrl"
                placeholder="填入群机器人 Webhook 地址，留空则只记录告警不推送"
                clearable
              />
            </label>
          </div>
          <div class="notice-actions">
            <button class="btn-primary" @click="handleSaveNotificationSettings" :disabled="settingsSaving">
              {{ settingsSaving ? '保存中...' : '保存配置' }}
            </button>
            <button class="btn-ghost" @click="handleTestWebhook" :disabled="testing || !alertSettings.webhookUrl">
              {{ testing ? '发送中...' : '保存并测试' }}
            </button>
          </div>
        </div>

      </div>

      <div class="notification-history">
        <div class="history-head">
          <span class="notice-title">最近通知</span>
        </div>
        <div v-if="!data.notification_records.length" class="empty-card compact">
          <div class="empty-title">暂无通知记录</div>
          <div class="empty-desc">触发告警或测试通知后会显示发送结果</div>
        </div>
        <div
          v-for="record in data.notification_records"
          :key="record.id"
          class="notification-row"
        >
          <div class="notification-main">
            <div class="notification-title">{{ record.title }}</div>
            <div class="meta-row">
              <span>{{ notificationChannelLabel(record.channel_type) }}</span>
              <span>{{ formatDateTime(record.created_at) }}</span>
              <span v-if="record.response_status">HTTP {{ record.response_status }}</span>
            </div>
            <div v-if="record.error_message" class="notification-error">
              {{ record.error_message }}
            </div>
          </div>
          <span :class="['status-badge', notificationStatusClass(record.status)]">
            {{ notificationStatusLabel(record.status) }}
          </span>
        </div>
      </div>
    </section>

    <el-drawer
      v-model="detailDrawerVisible"
      title="告警详情"
      direction="rtl"
      size="380px"
      class="alert-detail-drawer"
    >
      <div v-if="selectedAlert" class="drawer-body">
        <div class="drawer-title-row">
          <span :class="['level-badge', selectedAlert.level]">{{ alertLevelLabel(selectedAlert.level) }}</span>
          <strong>{{ selectedAlert.title }}</strong>
        </div>
        <dl class="detail-list">
          <div>
            <dt>告警对象</dt>
            <dd>{{ selectedAlert.resource_name || '平台规则' }}</dd>
          </div>
          <div>
            <dt>告警类型</dt>
            <dd>{{ alertCategoryLabel(selectedAlert) }}</dd>
          </div>
          <div>
            <dt>触发原因</dt>
            <dd>{{ selectedAlert.detail }}</dd>
          </div>
          <div>
            <dt>更新时间</dt>
            <dd>{{ selectedAlert.time ? formatDateTime(selectedAlert.time) : '等待下次检测' }}</dd>
          </div>
        </dl>
        <div class="drawer-actions">
          <button
            v-if="isChannelStatusAlert(selectedAlert)"
            class="btn-primary"
            @click="handleReset(selectedAlert.resource_id, selectedAlert.resource_name)"
          >
            重置渠道
          </button>
          <button
            v-else-if="isChannelBalanceAlert(selectedAlert)"
            class="btn-primary"
            @click="goToAlertResource(selectedAlert)"
          >
            前往处理
          </button>
          <button
            v-else-if="isOrgBalanceAlert(selectedAlert) || isUserBalanceAlert(selectedAlert)"
            class="btn-primary"
            @click="goToAlertResource(selectedAlert)"
          >
            {{ isUserBalanceAlert(selectedAlert) ? '前往调账' : '前往充值' }}
          </button>
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="ruleDialogVisible" :title="editingRule ? '编辑告警规则' : '添加告警规则'" width="560px" class="dark-dialog">
      <el-form :model="ruleForm" label-position="top" size="small" class="dark-form">
        <el-form-item label="规则名称" required>
          <el-input v-model="ruleForm.name" placeholder="例如：平台错误率过高" />
        </el-form-item>
        <div class="form-grid">
          <el-form-item label="监控指标" required>
            <DarkSelect v-model="ruleForm.metric" :options="metricOptions" style="width:100%" @change="handleMetricChange" />
          </el-form-item>
          <el-form-item label="比较运算符" required>
            <DarkSelect v-model="ruleForm.operator" :options="operatorOptions" style="width:100%" />
          </el-form-item>
        </div>
        <div class="form-grid">
          <el-form-item :label="thresholdConfig.thresholdLabel" required>
            <div class="number-with-unit">
              <el-input-number
                v-model="displayThreshold"
                :min="thresholdConfig.min"
                :max="thresholdConfig.max"
                :step="thresholdConfig.step"
                :precision="thresholdConfig.precision"
                class="number-input"
                controls-position="right"
              />
              <span class="number-unit">{{ thresholdConfig.unit }}</span>
            </div>
            <div class="form-hint">{{ thresholdConfig.hint }}</div>
          </el-form-item>
          <el-form-item label="统计时间窗口" required>
            <div class="number-with-unit">
              <el-input-number
                v-model="ruleForm.window_minutes"
                :min="1"
                :max="1440"
                :step="5"
                :precision="0"
                class="number-input"
                controls-position="right"
              />
              <span class="number-unit">分钟</span>
            </div>
            <div class="form-hint">平台只统计最近这段时间内的数据，例如 15 分钟窗口只看最近 15 分钟。</div>
          </el-form-item>
        </div>
        <div class="form-grid">
          <el-form-item label="限定模型">
            <el-input v-model="ruleForm.model_name" placeholder="留空表示全局" clearable />
          </el-form-item>
          <el-form-item label="限定供应商ID">
            <el-input v-model="ruleForm.channel_id" placeholder="留空表示全局" clearable />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <button class="btn-ghost" @click="ruleDialogVisible = false">取消</button>
        <button class="btn-primary" @click="handleSaveRule" :disabled="ruleSaving">{{ ruleSaving ? '保存中...' : '保存' }}</button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import {
  getAlertsStatus, testWebhook, resetChannelStatus,
  getAlertRules, createAlertRule, createRecommendedAlertRules,
  updateAlertRule, deleteAlertRule,
  getSettings, updateSettings
} from '../api'
import DarkSelect from '../components/DarkSelect.vue'
import {
  alertRuleMetricConfigs,
  formatRuleThreshold,
  fromDisplayThreshold,
  getAlertRuleMetricConfig,
  getCustomAlertRuleMetricOptions,
  getDefaultAlertRuleValues,
  toDisplayThreshold,
} from '../utils/alert-rule-form'
import { formatServerDateTime } from '../utils/datetime'

const router = useRouter()
const loading = ref(false)
const testing = ref(false)
const rulesLoading = ref(false)
const ruleSaving = ref(false)
const recommendedLoading = ref(false)
const settingsLoading = ref(false)
const settingsSaving = ref(false)
const resetLoading = reactive({})

const activeTab = ref('alerts')
const alertFilter = ref('all')
const monitorFilter = ref('all')
const ruleFilter = ref('all')
const detailDrawerVisible = ref(false)
const selectedAlert = ref(null)

const metricLabels = Object.fromEntries(
  Object.entries(alertRuleMetricConfigs).map(([key, config]) => [key, config.label])
)
const operatorLabels = {
  gt: '>',
  lt: '<',
  gte: '>=',
  lte: '<=',
  eq: '=',
}

const metricOptions = getCustomAlertRuleMetricOptions()

const operatorOptions = [
  { value: 'gt', label: '> 大于' },
  { value: 'gte', label: '>= 大于等于' },
  { value: 'lt', label: '< 小于' },
  { value: 'lte', label: '<= 小于等于' },
  { value: 'eq', label: '= 等于' },
]

const webhookTypeOptions = [
  { value: 'dingtalk', label: '钉钉' },
  { value: 'feishu', label: '飞书' },
  { value: 'wecom', label: '企业微信' },
]

const data = reactive({
  alerts: [],
  summary: { total: 0, error: 0, warning: 0 },
  down_channels: [],
  channel_balance_alerts: [],
  low_balance_orgs: [],
  low_balance_users: [],
  notification_records: [],
  builtin_alerts: { active: 0, resolved: 0, notified: 0 },
  threshold: 10,
  user_threshold: 10,
})

const alertRules = ref([])
const ruleDialogVisible = ref(false)
const editingRule = ref(null)
const ruleForm = reactive({
  name: '',
  metric: 'error_rate',
  operator: 'gte',
  threshold: 0.5,
  window_minutes: 15,
  model_name: '',
  channel_id: '',
  webhook_url: '',
  is_active: true,
})

const alertSettings = reactive({
  webhookType: 'dingtalk',
  webhookUrl: '',
  lowBalanceEnabled: true,
  lowBalanceThreshold: 10,
  userLowBalanceEnabled: true,
  userLowBalanceThreshold: 10,
})

const thresholdConfig = computed(() => getAlertRuleMetricConfig(ruleForm.metric))
const displayThreshold = computed({
  get: () => toDisplayThreshold(ruleForm.metric, ruleForm.threshold),
  set: value => {
    ruleForm.threshold = fromDisplayThreshold(ruleForm.metric, value)
  },
})

const monitorItems = [
  {
    key: 'availability',
    title: '可用性',
    status: '已接入',
    badge: 'green',
    type: 'connected',
    desc: '供应商、渠道是否可用',
    source: '渠道状态、连续失败、自动降级',
  },
  {
    key: 'quality',
    title: '调用质量',
    status: '可配置',
    badge: 'blue',
    type: 'configurable',
    desc: '错误率、延迟、TTFT、超时',
    source: '调用日志与规则阈值',
  },
  {
    key: 'balance_cost',
    title: '余额与成本',
    status: '已接入',
    badge: 'green',
    type: 'connected',
    desc: '供应商余额、组织余额、普通用户余额',
    source: '供应商余额风控与账户余额阈值',
  },
  {
    key: 'traffic_abuse',
    title: '流量与滥用',
    status: '可配置',
    badge: 'blue',
    type: 'configurable',
    desc: '请求量、调用突增、Token 消耗异常',
    source: '请求数规则，Token 指标待增强',
  },
  {
    key: 'task_stability',
    title: '任务稳定性',
    status: '已接入',
    badge: 'green',
    type: 'connected',
    desc: '图片、视频、异步任务失败或卡住',
    source: '任务表状态、超时配置、轮询失败次数',
  },
  {
    key: 'system_notification',
    title: '系统与通知',
    status: '已接入',
    badge: 'green',
    type: 'connected',
    desc: 'Worker、Scheduler、Redis、Webhook',
    source: '心跳、Redis 探活、通知发送记录',
  },
]

const tabItems = computed(() => [
  { key: 'alerts', label: '告警列表', desc: '当前风险', count: data.summary.total },
  { key: 'monitoring', label: '监控范围', desc: '已接入能力', count: monitorItems.length },
  { key: 'rules', label: '规则设置', desc: '内置与自定义', count: alertRules.value.length },
  { key: 'notification', label: '通知设置', desc: 'Webhook', count: null },
])

const alertCategoryDefinitions = [
  { key: 'channel', label: '渠道异常' },
  { key: 'balance', label: '余额风险' },
  { key: 'quality', label: '调用质量' },
  { key: 'traffic', label: '流量异常' },
  { key: 'task', label: '任务异常' },
  { key: 'system', label: '系统异常' },
  { key: 'notification', label: '通知异常' },
  { key: 'other', label: '其他' },
]
const knownAlertCategories = new Set(alertCategoryDefinitions.map(item => item.key))

const alertFilters = computed(() => [
  { key: 'all', label: '全部', count: data.alerts.length },
  ...alertCategoryDefinitions
    .map(item => ({
      ...item,
      count: data.alerts.filter(alert => alertCategoryKey(alert) === item.key).length,
    }))
    .filter(item => item.count > 0 || ['channel', 'balance', 'quality'].includes(item.key)),
])

const monitorFilters = [
  { key: 'all', label: '全部' },
  { key: 'connected', label: '已接入' },
  { key: 'configurable', label: '可配置' },
]

const ruleFilters = computed(() => [
  { key: 'all', label: '全部', count: alertRules.value.length },
  { key: 'quality', label: '调用质量', count: alertRules.value.filter(rule => ruleCategoryKey(rule) === 'quality').length },
  { key: 'traffic', label: '流量异常', count: alertRules.value.filter(rule => ruleCategoryKey(rule) === 'traffic').length },
])

const filteredAlerts = computed(() => data.alerts.filter(alert => {
  if (alertFilter.value === 'all') return true
  return alertCategoryKey(alert) === alertFilter.value
}))

const filteredMonitorItems = computed(() => {
  if (monitorFilter.value === 'all') return monitorItems
  return monitorItems.filter(item => item.type === monitorFilter.value)
})

const filteredAlertRules = computed(() => {
  return alertRules.value.filter(rule => {
    if (['quality', 'traffic'].includes(ruleFilter.value) && ruleCategoryKey(rule) !== ruleFilter.value) return false
    return true
  })
})

function formatDateTime(value) {
  return formatServerDateTime(value) || ''
}

function alertLevelLabel(level) {
  return level === 'error' ? '严重' : '警告'
}

function isChannelStatusAlert(alert) {
  return alert?.type === 'channel_down' || alert?.type === 'channel_degraded'
}

function isChannelBalanceAlert(alert) {
  return Boolean(alert?.type?.startsWith('channel_balance_'))
}

function isOrgBalanceAlert(alert) {
  return alert?.type === 'low_balance' && alert?.resource_type === 'organization'
}

function isUserBalanceAlert(alert) {
  return alert?.type === 'user_low_balance' || (alert?.type === 'low_balance' && alert?.resource_type === 'user')
}

function isTaskAlert(alert) {
  return alertCategoryKey(alert) === 'task'
}

function alertCategoryKey(alert) {
  if (knownAlertCategories.has(alert?.category)) return alert.category
  if (isChannelStatusAlert(alert)) return 'channel'
  if (isChannelBalanceAlert(alert) || isOrgBalanceAlert(alert) || isUserBalanceAlert(alert)) return 'balance'
  return 'other'
}

function alertCategoryLabel(alert) {
  return alertCategoryDefinitions.find(item => item.key === alertCategoryKey(alert))?.label || '其他'
}

function ruleCategoryKey(rule) {
  if (['error_rate', 'latency_avg', 'ttft_avg'].includes(rule?.metric)) return 'quality'
  if (rule?.metric === 'request_count') return 'traffic'
  if (rule?.metric === 'balance') return 'balance'
  return 'other'
}

function notificationStatusLabel(status) {
  return {
    sent: '已发送',
    failed: '失败',
    not_configured: '未配置',
    deduplicated: '已去重',
  }[status] || status || '未知'
}

function notificationStatusClass(status) {
  return {
    sent: 'green',
    failed: 'red',
    not_configured: 'muted',
    deduplicated: 'muted',
  }[status] || 'muted'
}

function notificationChannelLabel(channelType) {
  return {
    dingtalk: '钉钉',
    feishu: '飞书',
    wecom: '企业微信',
    system: '系统',
    unknown: '未知渠道',
  }[channelType] || channelType || '未知渠道'
}

function formatRuleScope(rule) {
  if (rule.model_name) return `模型 ${rule.model_name}`
  if (rule.channel_id) return `供应商 ${String(rule.channel_id).slice(0, 8)}...`
  return '全局'
}

function formatRuleCondition(rule) {
  return `${metricLabels[rule.metric] || rule.metric} ${operatorLabels[rule.operator] || rule.operator} ${formatRuleThreshold(rule.metric, rule.threshold)}`
}

function showAlertDetail(alert) {
  selectedAlert.value = alert
  detailDrawerVisible.value = true
}

function goToAlertResource(alert) {
  detailDrawerVisible.value = false
  if (isChannelBalanceAlert(alert)) {
    router.push('/channels')
    return
  }
  if (isUserBalanceAlert(alert)) {
    router.push('/users')
    return
  }
  if (isOrgBalanceAlert(alert)) {
    router.push('/organizations')
  }
}

async function load() {
  loading.value = true
  try {
    const res = await getAlertsStatus({ suppressErrorMessage: true })
    data.alerts = res.alerts || []
    data.summary = res.summary || { total: 0, error: 0, warning: 0 }
    data.down_channels = res.down_channels || []
    data.channel_balance_alerts = res.channel_balance_alerts || []
    data.low_balance_orgs = res.low_balance_orgs || []
    data.low_balance_users = res.low_balance_users || []
    data.notification_records = res.notification_records || []
    data.builtin_alerts = res.builtin_alerts || { active: 0, resolved: 0, notified: 0 }
    data.threshold = res.threshold || 10
    data.user_threshold = res.user_threshold || 10
  } catch (e) {
    console.warn('Operation failed:', e)
  } finally {
    loading.value = false
  }
  await loadRules()
}

async function loadAlertSettings() {
  settingsLoading.value = true
  try {
    const settings = await getSettings({ suppressErrorMessage: true })
    if (settings.alert_webhook_type) {
      alertSettings.webhookType = settings.alert_webhook_type.value || 'dingtalk'
    }
    if (settings.alert_webhook) {
      alertSettings.webhookUrl = settings.alert_webhook.value || ''
    }
    if (settings.alert_low_balance) {
      alertSettings.lowBalanceThreshold = parseFloat(settings.alert_low_balance.value || '10')
    }
    if (settings.alert_low_balance_enabled) {
      alertSettings.lowBalanceEnabled = settings.alert_low_balance_enabled.value !== 'false'
    }
    if (settings.alert_user_low_balance) {
      alertSettings.userLowBalanceThreshold = parseFloat(settings.alert_user_low_balance.value || '10')
    }
    if (settings.alert_user_low_balance_enabled) {
      alertSettings.userLowBalanceEnabled = settings.alert_user_low_balance_enabled.value !== 'false'
    }
  } catch (e) {
    console.warn('Operation failed:', e)
  } finally {
    settingsLoading.value = false
  }
}

async function persistAlertSettings(payload, successMessage, options = {}) {
  settingsSaving.value = true
  try {
    await updateSettings(payload)
    if (!options.silent) ElMessage.success(successMessage)
    await loadAlertSettings()
    await load()
  } catch (e) {
    console.warn('Operation failed:', e)
    throw e
  } finally {
    settingsSaving.value = false
  }
}

async function handleSaveNotificationSettings(options = {}) {
  await persistAlertSettings({
    alert_webhook_type: alertSettings.webhookType,
    alert_webhook: alertSettings.webhookUrl,
  }, '通知配置已保存', options)
}

async function handleSaveBalanceSettings(options = {}) {
  await persistAlertSettings({
    alert_low_balance_enabled: alertSettings.lowBalanceEnabled,
    alert_low_balance: alertSettings.lowBalanceThreshold,
    alert_user_low_balance_enabled: alertSettings.userLowBalanceEnabled,
    alert_user_low_balance: alertSettings.userLowBalanceThreshold,
  }, '余额规则已保存', options)
}

async function loadRules() {
  rulesLoading.value = true
  try {
    alertRules.value = await getAlertRules({ suppressErrorMessage: true })
  } catch (e) {
    console.warn('Operation failed:', e)
  } finally {
    rulesLoading.value = false
  }
}

async function handleReset(channelId, channelName) {
  try {
    await ElMessageBox.confirm(
      `确定重置供应商「${channelName}」的状态为正常？`,
      '重置供应商状态',
      { type: 'warning', confirmButtonText: '重置', cancelButtonText: '取消' }
    )
    resetLoading[channelId] = true
    await resetChannelStatus(channelId)
    ElMessage.success('已重置')
    detailDrawerVisible.value = false
    await load()
  } catch (e) {
    console.warn('Operation failed:', e)
  } finally {
    resetLoading[channelId] = false
  }
}

async function handleTestWebhook() {
  if (!alertSettings.webhookUrl) {
    ElMessage.warning('请先填写 Webhook URL')
    return
  }
  testing.value = true
  try {
    await handleSaveNotificationSettings({ silent: true })
    await testWebhook()
    ElMessage.success('测试消息已发送，请检查通知渠道')
  } catch (e) {
    console.warn('Operation failed:', e)
  } finally {
    testing.value = false
  }
}

function showRuleDialog(rule = null) {
  editingRule.value = rule
  if (rule) {
    Object.assign(ruleForm, {
      name: rule.name,
      metric: rule.metric,
      operator: rule.operator,
      threshold: rule.threshold,
      window_minutes: rule.window_minutes,
      model_name: rule.model_name || '',
      channel_id: rule.channel_id || '',
      webhook_url: rule.webhook_url || '',
      is_active: rule.is_active,
    })
  } else {
    const defaults = getDefaultAlertRuleValues('error_rate')
    Object.assign(ruleForm, {
      name: '',
      metric: 'error_rate',
      operator: defaults.operator,
      threshold: defaults.threshold,
      window_minutes: defaults.window_minutes,
      model_name: '',
      channel_id: '',
      webhook_url: '',
      is_active: true,
    })
  }
  ruleDialogVisible.value = true
}

function handleMetricChange(metric) {
  Object.assign(ruleForm, getDefaultAlertRuleValues(metric))
}

async function handleSaveRule() {
  if (!ruleForm.name) {
    ElMessage.warning('请输入规则名称')
    return
  }
  ruleSaving.value = true
  try {
    const payload = { ...ruleForm }
    if (!payload.model_name) payload.model_name = null
    if (!payload.channel_id) payload.channel_id = null
    if (!payload.webhook_url) payload.webhook_url = null

    if (editingRule.value) {
      await updateAlertRule(editingRule.value.id, payload)
      ElMessage.success('规则已更新')
    } else {
      await createAlertRule(payload)
      ElMessage.success('规则已创建')
    }
    ruleDialogVisible.value = false
    await loadRules()
  } catch (e) {
    console.warn('Operation failed:', e)
  } finally {
    ruleSaving.value = false
  }
}

async function handleCreateRecommendedRules() {
  recommendedLoading.value = true
  try {
    const res = await createRecommendedAlertRules()
    const created = res.created_count || 0
    const skipped = res.skipped_count || 0
    if (created > 0) {
      ElMessage.success(`已生成 ${created} 条推荐规则`)
    } else {
      ElMessage.info(skipped > 0 ? '推荐规则已存在' : '没有可生成的推荐规则')
    }
    await loadRules()
  } catch (e) {
    console.warn('Operation failed:', e)
  } finally {
    recommendedLoading.value = false
  }
}

async function handleToggleRule(rule, val) {
  try {
    await updateAlertRule(rule.id, { is_active: val })
    ElMessage.success(val ? '已启用' : '已禁用')
  } catch {
    rule.is_active = !val
  }
}

async function handleDeleteRule(rule) {
  try {
    await ElMessageBox.confirm(
      `确定删除告警规则「${rule.name}」？`,
      '删除告警规则',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
    await deleteAlertRule(rule.id)
    ElMessage.success('已删除')
    await loadRules()
  } catch (e) {
    console.warn('Operation failed:', e)
  }
}

let timer = null
onMounted(() => {
  load()
  loadAlertSettings()
  timer = setInterval(load, 30000)
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.alert-center { min-height: 100%; }

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}
.page-title {
  font-family: var(--font-sans);
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0;
  color: var(--color-text-primary);
}
.page-desc { font-size: 13px; color: var(--color-text-muted); margin-top: 4px; }
.notice-actions,
.alert-actions,
.rule-actions,
.drawer-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.btn-primary,
.btn-ghost {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 32px;
  border-radius: 7px;
  font-family: var(--font-sans);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s, color 0.15s, opacity 0.15s;
  white-space: nowrap;
}
.btn-primary {
  padding: 0 14px;
  color: #fff;
  background: var(--color-primary);
  border: 1px solid var(--color-primary);
}
.btn-primary:hover { opacity: 0.92; }
.btn-primary:disabled,
.btn-ghost:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-ghost {
  padding: 0 12px;
  color: var(--color-text-muted);
  background: #fff;
  border: 1px solid var(--color-border);
}
.btn-ghost:hover { color: var(--color-primary); border-color: rgba(124,58,237,0.35); background: rgba(124,58,237,0.04); }
.btn-ghost.btn-danger { color: var(--color-danger); }
.btn-ghost.btn-danger:hover { border-color: rgba(244,63,94,0.28); background: rgba(244,63,94,0.04); }

.top-tabs {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 20px;
}
.top-tab {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 7px;
  min-height: 70px;
  padding: 15px 18px;
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: 12px;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s, background 0.15s;
}
.top-tab:hover {
  border-color: rgba(124,58,237,0.22);
  box-shadow: 0 4px 14px rgba(15,23,42,0.04);
}
.top-tab.active {
  background: #fbf9ff;
  border-color: rgba(124,58,237,0.38);
  box-shadow: 0 6px 18px rgba(124,58,237,0.08);
}
.tab-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 800;
  color: var(--color-text-primary);
}
.top-tab.active .tab-title { color: var(--color-primary); }
.tab-count,
.pill-count {
  font-style: normal;
  font-size: 11px;
  font-weight: 800;
  font-family: var(--font-mono);
}
.tab-count {
  padding: 2px 7px;
  border-radius: 999px;
  color: #fff;
  background: var(--color-primary);
}
.tab-desc { font-size: 12px; color: var(--color-text-muted); }

.tab-panel { margin-top: 4px; }
.filter-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.pill-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 30px;
  padding: 5px 12px;
  border-radius: 16px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--color-text-secondary);
  background: #fff;
  border: 1px solid var(--color-border);
  cursor: pointer;
  user-select: none;
  transition: border-color 0.12s, background 0.12s, color 0.12s;
}
.pill-tag:hover { border-color: var(--color-primary); color: var(--color-primary); }
.pill-tag.active { color: var(--color-primary); background: rgba(124,58,237,0.08); border-color: rgba(124,58,237,0.3); }
.pill-count { opacity: 0.65; }

.alert-list,
.rule-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.alert-card,
.rule-card,
.monitor-card,
.balance-rule-card,
.notice-card,
.empty-card {
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.alert-card,
.rule-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 15px 18px;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.alert-card:hover,
.rule-card:hover {
  border-color: rgba(124,58,237,0.16);
  box-shadow: 0 4px 16px rgba(15,23,42,0.04);
}
.alert-card.error {
  border-color: rgba(244,63,94,0.14);
  background: linear-gradient(90deg, rgba(244,63,94,0.025), #fff 18%);
}
.alert-card.warning {
  border-color: rgba(245,158,11,0.16);
  background: linear-gradient(90deg, rgba(245,158,11,0.026), #fff 18%);
}
.alert-main,
.rule-main {
  flex: 1;
  min-width: 0;
}
.alert-head,
.rule-head,
.monitor-head,
.notice-head,
.drawer-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.alert-head,
.rule-head { margin-bottom: 7px; }
.alert-title,
.rule-name,
.monitor-title,
.notice-title {
  font-size: 14px;
  font-weight: 800;
  color: var(--color-text-primary);
}
.alert-detail,
.rule-desc,
.monitor-desc,
.notice-desc {
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--color-text-secondary);
}
.meta-row,
.monitor-source,
.notice-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 8px;
  font-size: 11.5px;
  color: var(--color-text-muted);
}
.category-badge,
.level-badge,
.status-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 22px;
  padding: 2px 8px;
  border-radius: 7px;
  font-size: 11.5px;
  font-weight: 800;
  font-family: var(--font-sans);
  white-space: nowrap;
}
.category-badge.channel { color: #2563eb; background: rgba(37,99,235,0.08); }
.category-badge.balance { color: var(--color-warning); background: rgba(245,158,11,0.1); }
.category-badge.quality { color: var(--color-primary); background: rgba(124,58,237,0.08); }
.category-badge.traffic { color: #0891b2; background: rgba(8,145,178,0.08); }
.category-badge.notification { color: #7c3aed; background: rgba(124,58,237,0.08); }
.category-badge.task,
.category-badge.system,
.category-badge.other { color: var(--color-text-muted); background: rgba(100,116,139,0.08); }
.level-text {
  font-weight: 800;
}
.level-text.error { color: var(--color-danger); }
.level-text.warning { color: var(--color-warning); }
.level-badge.error { color: var(--color-danger); background: rgba(244,63,94,0.08); }
.level-badge.warning { color: var(--color-warning); background: rgba(245,158,11,0.1); }
.status-badge.green { color: var(--color-success); background: rgba(16,185,129,0.09); }
.status-badge.blue { color: var(--color-primary); background: rgba(124,58,237,0.08); }
.status-badge.red { color: var(--color-danger); background: rgba(244,63,94,0.08); }
.status-badge.muted { color: var(--color-text-muted); background: rgba(100,116,139,0.08); }

.monitor-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 12px;
}
.monitor-card { padding: 16px; }
.monitor-head,
.notice-head { justify-content: space-between; margin-bottom: 8px; }
.rule-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.rule-action-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
  margin-bottom: 2px;
}
.custom-rule-filters {
  flex: 1;
  min-width: 0;
  margin-bottom: 0;
}

.section-block {
  margin-bottom: 12px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.section-title {
  font-size: 14px;
  font-weight: 800;
  color: var(--color-text-primary);
}
.section-desc {
  margin-top: 3px;
  font-size: 12px;
  color: var(--color-text-muted);
}
.balance-rule-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.balance-rule-card {
  min-height: 150px;
  padding: 16px;
}
.compact-field {
  margin-top: 14px;
}
.inline-action {
  margin-top: 14px;
}

.notice-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
}
.notice-card { padding: 18px; }
.notice-card.subtle { background: rgba(255,255,255,0.72); }
.notice-actions { margin-top: 14px; justify-content: flex-start; }
.notice-form {
  display: grid;
  grid-template-columns: 160px minmax(0, 1fr);
  gap: 12px;
  margin-top: 14px;
}
.notice-form.compact {
  grid-template-columns: minmax(0, 220px);
}
.notice-field {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 7px;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 700;
}
.notice-field.wide {
  min-width: 0;
}
.notice-field :deep(.el-input__wrapper),
.notice-field :deep(.el-input-number .el-input__wrapper),
.notice-field :deep(.ds-trigger) {
  min-height: 36px;
  box-sizing: border-box;
}

.notification-history {
  margin-top: 12px;
  overflow: hidden;
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.history-head {
  display: flex;
  align-items: center;
  min-height: 48px;
  padding: 0 18px;
  border-bottom: 1px solid var(--color-border-light);
}
.notification-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 18px;
}
.notification-row + .notification-row {
  border-top: 1px solid var(--color-border-light);
}
.notification-main {
  flex: 1;
  min-width: 0;
}
.notification-title {
  overflow: hidden;
  font-size: 13px;
  font-weight: 800;
  color: var(--color-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.notification-error {
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--color-danger);
}
.empty-card.compact {
  border: 0;
  border-radius: 0;
  padding: 28px 18px;
}

.empty-card {
  padding: 44px 20px;
  text-align: center;
}
.empty-title {
  font-size: 14px;
  font-weight: 800;
  color: var(--color-text-primary);
}
.empty-desc {
  margin-top: 6px;
  font-size: 12.5px;
  color: var(--color-text-muted);
}
.empty-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-top: 16px;
}

.drawer-body { padding-right: 4px; }
.drawer-title-row { align-items: flex-start; margin-bottom: 18px; }
.drawer-title-row strong {
  font-size: 15px;
  line-height: 1.45;
  color: var(--color-text-primary);
}
.detail-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin: 0;
}
.detail-list div {
  padding-bottom: 12px;
  border-bottom: 1px solid var(--color-border-light);
}
.detail-list dt {
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--color-text-muted);
}
.detail-list dd {
  margin: 0;
  font-size: 13px;
  line-height: 1.55;
  color: var(--color-text-primary);
}
.drawer-actions { margin-top: 18px; justify-content: flex-start; }

.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; }
.form-hint {
  min-height: 18px;
  margin-top: 6px;
  font-size: 11px;
  line-height: 1.55;
  color: var(--color-text-muted);
}
.dark-form :deep(.el-input__wrapper),
.dark-form :deep(.el-input-number .el-input__wrapper),
.dark-form :deep(.ds-trigger) {
  min-height: 36px;
  box-sizing: border-box;
}
.number-with-unit {
  position: relative;
  width: 100%;
}
.number-input,
.number-with-unit :deep(.el-input-number) {
  width: 100%;
}
.number-with-unit :deep(.el-input__inner) {
  padding-right: 56px;
  text-align: left;
}
.number-unit {
  position: absolute;
  top: 50%;
  right: 38px;
  z-index: 1;
  transform: translateY(-50%);
  color: var(--color-text-muted);
  font-size: 12px;
  pointer-events: none;
}

@media (max-width: 960px) {
  .top-tabs,
  .balance-rule-grid { grid-template-columns: 1fr 1fr; }
  .alert-card,
  .rule-card { align-items: flex-start; flex-direction: column; }
  .alert-actions,
  .rule-actions { width: 100%; justify-content: flex-start; flex-wrap: wrap; }
}

@media (max-width: 640px) {
  .page-header,
  .rule-action-row { flex-direction: column; align-items: stretch; }
  .top-tabs,
  .balance-rule-grid,
  .notice-grid,
  .notice-form,
  .form-grid { grid-template-columns: 1fr; }
}
</style>
