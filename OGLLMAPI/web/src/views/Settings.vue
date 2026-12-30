<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">系统设置</h2>
        <p class="page-desc">全局参数配置，影响所有用户和组织</p>
      </div>
      <button class="btn-primary" @click="handleSave" :disabled="saving">
        {{ saving ? '保存中...' : '保存设置' }}
      </button>
    </div>

    <div v-if="loading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载系统设置">
      <el-skeleton :rows="10" animated />
    </div>
    <div v-else class="settings-grid">

      <!-- 计费设置 -->
      <div class="tech-card">
        <div class="card-header"><h3>计费设置</h3></div>
        <div class="card-body-pad">
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">全局计费倍率</div>
              <div class="setting-desc">用户实际收费 = 发布模型定价 × 倍率。1.0 表示按定价收费，1.3 表示加价 30%</div>
            </div>
            <el-input-number v-model="form.markup_rate" :min="0.1" :max="100" :precision="2"
              :step="0.1" style="width:160px" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">新用户默认 RPM 限制</div>
              <div class="setting-desc">新建用户/密钥时的默认每分钟请求数上限</div>
            </div>
            <el-input-number v-model="form.default_rpm" :min="1" :max="100000" style="width:160px" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">新用户默认额度</div>
              <div class="setting-desc">新建 API Key 的默认消费额度，-1 表示无限制</div>
            </div>
            <el-input-number v-model="form.default_quota" :min="-1" :precision="2" style="width:160px" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">图片/视频生成分钟限制</div>
              <div class="setting-desc">单个用户每分钟最多发起多少次图片或视频生成请求，超过后提示并发限制</div>
            </div>
            <el-input-number v-model="form.media_generation_limit_per_minute" :min="1" :max="1000" style="width:160px" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">开户体验金</div>
              <div class="setting-desc">新组织和新独立用户默认赠送金额。组织成员不赠送，继续使用所属组织余额</div>
            </div>
            <el-input-number v-model="form.experience_gift_amount" :min="0" :precision="2" style="width:160px" />
          </div>
        </div>
      </div>

      <!-- 用户注册设置 -->
      <div class="tech-card">
        <div class="card-header"><h3>用户注册</h3></div>
        <div class="card-body-pad">
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">开放自助注册</div>
              <div class="setting-desc">关闭后外部用户无法通过 /api/auth/register 自助注册；开启后仍需邮箱验证码</div>
            </div>
            <el-switch v-model="form.allow_register" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">维护模式</div>
              <div class="setting-desc">开启后所有 /v1/* API 请求将返回 503，用于系统维护时临时停服</div>
            </div>
            <el-switch v-model="form.maintenance_mode" />
          </div>
        </div>
      </div>

      <!-- 媒体任务稳定性 -->
      <div class="tech-card">
        <div class="card-header"><h3>媒体任务稳定性</h3></div>
        <div class="card-body-pad">
          <div class="setting-block-title">账号运行中任务上限</div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">用户 / 组织管理员</div>
              <div class="setting-desc">限制单个账号同时运行中的图片、视频异步任务数，0 表示不限制</div>
            </div>
            <div class="inline-number-row">
              <label class="field-stack">
                <span class="field-caption">普通账号</span>
                <el-input-number v-model="form.media_running_task_limit_user" :min="0" :max="1000" />
              </label>
              <label class="field-stack">
                <span class="field-caption">组织管理</span>
                <el-input-number v-model="form.media_running_task_limit_org_admin" :min="0" :max="1000" />
              </label>
            </div>
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">平台管理员 / 组织 / 平台</div>
              <div class="setting-desc">限制管理账号、单个组织和全平台的运行中任务总量，防止媒体任务堆积</div>
            </div>
            <div class="inline-number-row three-columns">
              <label class="field-stack">
                <span class="field-caption">平台管理</span>
                <el-input-number v-model="form.media_running_task_limit_super_admin" :min="0" :max="1000" />
              </label>
              <label class="field-stack">
                <span class="field-caption">单组织</span>
                <el-input-number v-model="form.media_running_task_limit_org" :min="0" :max="10000" />
              </label>
              <label class="field-stack">
                <span class="field-caption">全平台</span>
                <el-input-number v-model="form.media_running_task_limit_platform" :min="0" :max="100000" />
              </label>
            </div>
          </div>
          <div class="setting-divider"></div>
          <div class="setting-block-title">提交与轮询保护</div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">单渠道提交并发</div>
              <div class="setting-desc">分别限制单个渠道模型绑定和单个渠道同时提交上游的任务数量</div>
            </div>
            <div class="inline-number-row">
              <label class="field-stack">
                <span class="field-caption">模型绑定</span>
                <el-input-number v-model="form.media_submit_concurrency_limit_binding" :min="0" :max="10000" />
              </label>
              <label class="field-stack">
                <span class="field-caption">渠道总量</span>
                <el-input-number v-model="form.media_submit_concurrency_limit_channel" :min="0" :max="10000" />
              </label>
            </div>
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">HTTP 超时</div>
              <div class="setting-desc">提交上游和查询上游的单次 HTTP 请求超时秒数，不代表生成总等待时间</div>
            </div>
            <div class="inline-number-row">
              <label class="field-stack">
                <span class="field-caption">提交秒</span>
                <el-input-number v-model="form.media_submit_http_timeout_seconds" :min="5" :max="300" />
              </label>
              <label class="field-stack">
                <span class="field-caption">查询秒</span>
                <el-input-number v-model="form.media_query_http_timeout_seconds" :min="5" :max="300" />
              </label>
            </div>
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">最长等待 / 轮询批量</div>
              <div class="setting-desc">媒体任务最长等待分钟数，以及 worker 每轮处理的任务数量</div>
            </div>
            <div class="inline-number-row three-columns">
              <label class="field-stack">
                <span class="field-caption">最长等待分钟</span>
                <el-input-number v-model="form.media_task_total_timeout_minutes" :min="1" :max="1440" />
              </label>
              <label class="field-stack">
                <span class="field-caption">每轮任务数</span>
                <el-input-number v-model="form.media_poll_batch_size" :min="1" :max="1000" />
              </label>
              <label class="field-stack">
                <span class="field-caption">单任务处理秒</span>
                <el-input-number v-model="form.media_poll_task_timeout_seconds" :min="1" :max="300" />
              </label>
            </div>
          </div>
        </div>
      </div>

      <!-- 用户邀请奖励 -->
      <div class="tech-card">
        <div class="card-header"><h3>用户邀请奖励</h3></div>
        <div class="card-body-pad">
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">开启用户邀请</div>
              <div class="setting-desc">开启后每个系统用户都有专属邀请码、邀请链接和二维码</div>
            </div>
            <el-switch v-model="form.user_invite_enabled" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">开启注册奖励</div>
              <div class="setting-desc">被邀请人注册成功后，邀请人获得个人余额奖励；不进入渠道结算</div>
            </div>
            <el-switch v-model="form.user_invite_reward_enabled" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">单次奖励金额</div>
              <div class="setting-desc">奖励金额会写入历史快照，后续调整不影响已发放记录</div>
            </div>
            <el-input-number v-model="form.user_invite_reward_amount" :min="0" :precision="2" :step="1" style="width:160px" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">每日自动入账上限</div>
              <div class="setting-desc">单个邀请人每天最多立即入账多少笔奖励，超过后进入延迟中</div>
            </div>
            <el-input-number v-model="form.user_invite_daily_reward_limit" :min="1" :step="1" style="width:160px" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">高频邀请验证</div>
              <div class="setting-desc">当天邀请达到该数量后，奖励需等被邀请人成功调用 API 或充值后发放</div>
            </div>
            <div class="inline-number-row">
              <el-input-number v-model="form.user_invite_high_volume_threshold" :min="0" :max="1000" />
              <el-switch v-model="form.user_invite_high_volume_require_activity" active-text="要求验证" inactive-text="只延迟" />
            </div>
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">开启邀请风控</div>
              <div class="setting-desc">按 IP、设备、邀请人频率和邮箱域名识别异常邀请，低风险自动发放，高风险自动拦截</div>
            </div>
            <el-switch v-model="form.user_invite_risk_control_enabled" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">可疑奖励延迟</div>
              <div class="setting-desc">可疑邀请不需要人工审核，观察期结束后自动发放，单位小时</div>
            </div>
            <el-input-number v-model="form.user_invite_pending_delay_hours" :min="1" :max="168" :step="1" style="width:160px" />
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">风险分阈值</div>
              <div class="setting-desc">达到可疑分进入延迟，达到高危分自动拦截</div>
            </div>
            <div class="inline-number-row">
              <el-input-number v-model="form.user_invite_medium_risk_score" :min="0" :max="100" :step="5" />
              <el-input-number v-model="form.user_invite_high_risk_score" :min="0" :max="150" :step="5" />
            </div>
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item compact-setting">
            <div class="setting-info">
              <div class="setting-label">异常注册阈值</div>
              <div class="setting-desc">依次为：同 IP 1小时、同 IP 24小时、同设备 24小时、同邀请人 24小时</div>
            </div>
            <div class="inline-number-row">
              <el-input-number v-model="form.user_invite_ip_hour_limit" :min="1" :max="100" />
              <el-input-number v-model="form.user_invite_ip_day_limit" :min="1" :max="100" />
              <el-input-number v-model="form.user_invite_device_day_limit" :min="1" :max="100" />
              <el-input-number v-model="form.user_invite_inviter_day_limit" :min="1" :max="1000" />
            </div>
          </div>
          <div class="setting-divider"></div>
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">组织用户可邀请</div>
              <div class="setting-desc">开启后组织成员也能获得个人邀请奖励，但仍不改变组织余额消费口径</div>
            </div>
            <el-switch v-model="form.user_invite_allow_org_users" />
          </div>
        </div>
      </div>

    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getSettings, updateSettings } from '../api'

const loading = ref(false)
const saving = ref(false)

const form = reactive({
  markup_rate: 1.0,
  default_rpm: 20,
  default_quota: -1,
  media_generation_limit_per_minute: 3,
  media_running_task_limit_user: 3,
  media_running_task_limit_org_admin: 3,
  media_running_task_limit_super_admin: 3,
  media_running_task_limit_org: 20,
  media_running_task_limit_platform: 100,
  media_submit_concurrency_limit_binding: 3,
  media_submit_concurrency_limit_channel: 15,
  media_submit_http_timeout_seconds: 30,
  media_query_http_timeout_seconds: 30,
  media_task_total_timeout_minutes: 10,
  media_poll_task_timeout_seconds: 30,
  media_poll_batch_size: 10,
  experience_gift_amount: 5,
  user_invite_enabled: true,
  user_invite_reward_enabled: true,
  user_invite_reward_amount: 3,
  user_invite_daily_reward_limit: 5,
  user_invite_allow_org_users: true,
  user_invite_risk_control_enabled: true,
  user_invite_pending_delay_hours: 24,
  user_invite_high_volume_threshold: 10,
  user_invite_high_volume_require_activity: true,
  user_invite_medium_risk_score: 30,
  user_invite_high_risk_score: 60,
  user_invite_ip_hour_limit: 3,
  user_invite_ip_day_limit: 5,
  user_invite_device_day_limit: 3,
  user_invite_inviter_hour_limit: 5,
  user_invite_inviter_day_limit: 20,
  user_invite_domain_day_limit: 10,
  allow_register: false,
  maintenance_mode: false,
})

async function load() {
  loading.value = true
  try {
    const data = await getSettings()
    if (data.markup_rate) form.markup_rate = parseFloat(data.markup_rate.value)
    if (data.default_rpm) form.default_rpm = parseInt(data.default_rpm.value)
    if (data.default_quota) form.default_quota = parseFloat(data.default_quota.value)
    if (data.media_generation_limit_per_minute) form.media_generation_limit_per_minute = parseInt(data.media_generation_limit_per_minute.value)
    if (data.media_running_task_limit_user) form.media_running_task_limit_user = parseInt(data.media_running_task_limit_user.value)
    if (data.media_running_task_limit_org_admin) form.media_running_task_limit_org_admin = parseInt(data.media_running_task_limit_org_admin.value)
    if (data.media_running_task_limit_super_admin) form.media_running_task_limit_super_admin = parseInt(data.media_running_task_limit_super_admin.value)
    if (data.media_running_task_limit_org) form.media_running_task_limit_org = parseInt(data.media_running_task_limit_org.value)
    if (data.media_running_task_limit_platform) form.media_running_task_limit_platform = parseInt(data.media_running_task_limit_platform.value)
    if (data.media_submit_concurrency_limit_binding) form.media_submit_concurrency_limit_binding = parseInt(data.media_submit_concurrency_limit_binding.value)
    if (data.media_submit_concurrency_limit_channel) form.media_submit_concurrency_limit_channel = parseInt(data.media_submit_concurrency_limit_channel.value)
    if (data.media_submit_http_timeout_seconds) form.media_submit_http_timeout_seconds = parseInt(data.media_submit_http_timeout_seconds.value)
    if (data.media_query_http_timeout_seconds) form.media_query_http_timeout_seconds = parseInt(data.media_query_http_timeout_seconds.value)
    if (data.media_task_total_timeout_minutes) form.media_task_total_timeout_minutes = parseInt(data.media_task_total_timeout_minutes.value)
    if (data.media_poll_task_timeout_seconds) form.media_poll_task_timeout_seconds = parseInt(data.media_poll_task_timeout_seconds.value)
    if (data.media_poll_batch_size) form.media_poll_batch_size = parseInt(data.media_poll_batch_size.value)
    if (data.experience_gift_amount) form.experience_gift_amount = parseFloat(data.experience_gift_amount.value)
    if (data.user_invite_enabled) form.user_invite_enabled = data.user_invite_enabled.value?.toLowerCase() === 'true'
    if (data.user_invite_reward_enabled) form.user_invite_reward_enabled = data.user_invite_reward_enabled.value?.toLowerCase() === 'true'
    if (data.user_invite_reward_amount) form.user_invite_reward_amount = parseFloat(data.user_invite_reward_amount.value)
    if (data.user_invite_daily_reward_limit) form.user_invite_daily_reward_limit = parseInt(data.user_invite_daily_reward_limit.value)
    if (data.user_invite_allow_org_users) form.user_invite_allow_org_users = data.user_invite_allow_org_users.value?.toLowerCase() === 'true'
    if (data.user_invite_risk_control_enabled) form.user_invite_risk_control_enabled = data.user_invite_risk_control_enabled.value?.toLowerCase() === 'true'
    if (data.user_invite_pending_delay_hours) form.user_invite_pending_delay_hours = parseInt(data.user_invite_pending_delay_hours.value)
    if (data.user_invite_high_volume_threshold) form.user_invite_high_volume_threshold = parseInt(data.user_invite_high_volume_threshold.value)
    if (data.user_invite_high_volume_require_activity) form.user_invite_high_volume_require_activity = data.user_invite_high_volume_require_activity.value?.toLowerCase() === 'true'
    if (data.user_invite_medium_risk_score) form.user_invite_medium_risk_score = parseInt(data.user_invite_medium_risk_score.value)
    if (data.user_invite_high_risk_score) form.user_invite_high_risk_score = parseInt(data.user_invite_high_risk_score.value)
    if (data.user_invite_ip_hour_limit) form.user_invite_ip_hour_limit = parseInt(data.user_invite_ip_hour_limit.value)
    if (data.user_invite_ip_day_limit) form.user_invite_ip_day_limit = parseInt(data.user_invite_ip_day_limit.value)
    if (data.user_invite_device_day_limit) form.user_invite_device_day_limit = parseInt(data.user_invite_device_day_limit.value)
    if (data.user_invite_inviter_hour_limit) form.user_invite_inviter_hour_limit = parseInt(data.user_invite_inviter_hour_limit.value)
    if (data.user_invite_inviter_day_limit) form.user_invite_inviter_day_limit = parseInt(data.user_invite_inviter_day_limit.value)
    if (data.user_invite_domain_day_limit) form.user_invite_domain_day_limit = parseInt(data.user_invite_domain_day_limit.value)
    if (data.allow_register) form.allow_register = data.allow_register.value?.toLowerCase() === 'true'
    if (data.maintenance_mode) form.maintenance_mode = data.maintenance_mode.value?.toLowerCase() === 'true'
  } finally { loading.value = false }
}

async function handleSave() {
  saving.value = true
  try {
    await updateSettings({
      markup_rate: form.markup_rate,
      default_rpm: form.default_rpm,
      default_quota: form.default_quota,
      media_generation_limit_per_minute: form.media_generation_limit_per_minute,
      media_running_task_limit_user: form.media_running_task_limit_user,
      media_running_task_limit_org_admin: form.media_running_task_limit_org_admin,
      media_running_task_limit_super_admin: form.media_running_task_limit_super_admin,
      media_running_task_limit_org: form.media_running_task_limit_org,
      media_running_task_limit_platform: form.media_running_task_limit_platform,
      media_submit_concurrency_limit_binding: form.media_submit_concurrency_limit_binding,
      media_submit_concurrency_limit_channel: form.media_submit_concurrency_limit_channel,
      media_submit_http_timeout_seconds: form.media_submit_http_timeout_seconds,
      media_query_http_timeout_seconds: form.media_query_http_timeout_seconds,
      media_task_total_timeout_minutes: form.media_task_total_timeout_minutes,
      media_poll_task_timeout_seconds: form.media_poll_task_timeout_seconds,
      media_poll_batch_size: form.media_poll_batch_size,
      experience_gift_amount: form.experience_gift_amount,
      user_invite_enabled: form.user_invite_enabled,
      user_invite_reward_enabled: form.user_invite_reward_enabled,
      user_invite_reward_amount: form.user_invite_reward_amount,
      user_invite_reward_trigger: 'register_success',
      user_invite_daily_reward_limit: form.user_invite_daily_reward_limit,
      user_invite_allow_org_users: form.user_invite_allow_org_users,
      user_invite_risk_control_enabled: form.user_invite_risk_control_enabled,
      user_invite_pending_delay_hours: form.user_invite_pending_delay_hours,
      user_invite_high_volume_threshold: form.user_invite_high_volume_threshold,
      user_invite_high_volume_require_activity: form.user_invite_high_volume_require_activity,
      user_invite_medium_risk_score: form.user_invite_medium_risk_score,
      user_invite_high_risk_score: form.user_invite_high_risk_score,
      user_invite_ip_hour_limit: form.user_invite_ip_hour_limit,
      user_invite_ip_day_limit: form.user_invite_ip_day_limit,
      user_invite_device_day_limit: form.user_invite_device_day_limit,
      user_invite_inviter_hour_limit: form.user_invite_inviter_hour_limit,
      user_invite_inviter_day_limit: form.user_invite_inviter_day_limit,
      user_invite_domain_day_limit: form.user_invite_domain_day_limit,
      allow_register: form.allow_register,
      maintenance_mode: form.maintenance_mode,
    })
    ElMessage.success('设置已保存')
    await load()  // 重新从后端读取，验证持久化
  } finally { saving.value = false }
}

onMounted(load)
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
.btn-ghost:disabled { opacity: 0.4; cursor: not-allowed; }

.settings-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
}

.tech-card { background: #fff; border: 1px solid var(--color-border); border-radius: 14px; overflow: hidden; }
.card-header {
  padding: 16px 20px; border-bottom: 1px solid var(--color-border-light);
  display: flex; align-items: center; justify-content: space-between;
}
.card-header h3 { font-size: 14px; font-weight: 700; color: var(--color-text-primary); font-family: var(--font-sans); letter-spacing: -0.01em; }
.card-body-pad { padding: 8px 20px 20px; }

.setting-item {
  display: flex; align-items: center; justify-content: space-between;
  gap: 24px; padding: 16px 0;
}
.setting-info { flex: 1; min-width: 0; }
.setting-label {
  font-size: 13px; font-weight: 600; color: var(--color-text-primary);
  margin-bottom: 4px; line-height: 1.4;
}
.setting-desc {
  font-size: 12px; color: var(--color-text-muted);
  line-height: 1.6; max-width: 360px;
}
.setting-divider { height: 1px; background: var(--color-border-light); }

.setting-block-title {
  padding-top: 14px;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 700;
}

.compact-setting {
  align-items: flex-start;
}

.inline-number-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(120px, 1fr));
  gap: 8px;
  width: min(360px, 100%);
}

.inline-number-row.three-columns {
  grid-template-columns: repeat(3, minmax(92px, 1fr));
}

.inline-number-row :deep(.el-input-number) {
  width: 100%;
}

.field-stack {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-caption {
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 600;
  line-height: 1.2;
}

@media (max-width: 768px) {
  .settings-grid { grid-template-columns: 1fr; }
  .setting-item { align-items: flex-start; flex-direction: column; }
  .inline-number-row { width: 100%; }
  .inline-number-row.three-columns { grid-template-columns: 1fr; }
}
</style>
