<template>
  <div :class="['login-page', { 'is-en': currentLang === 'en' }]">
    <button
      class="login-lang-toggle"
      :title="currentLang === 'zh' ? t('lang.switchToEnglish') : t('lang.switchToChinese')"
      :aria-label="currentLang === 'zh' ? t('lang.switchToEnglish') : t('lang.switchToChinese')"
      @click="toggleLang"
    >
      {{ currentLang === 'zh' ? 'EN' : '中' }}
    </button>

    <!-- Left panel - branding -->
    <div class="login-left">
      <div class="left-bg"></div>
      <div class="left-grid"></div>
      <div class="left-orb left-orb-1"></div>
      <div class="left-orb left-orb-2"></div>
      <div class="left-orb left-orb-3"></div>

      <div class="left-inner">
      <div class="left-content">
        <RouterLink class="brand-logo" to="/" :aria-label="t('login.homeAria')">
          <div class="brand-icon">
            <img class="brand-icon-img" src="/og-logo.svg?v=20260423-g" alt="OG AI Center" />
          </div>
          <div class="brand-text">
            <span class="brand-name">OG AI Center</span>
            <span class="brand-tagline">{{ t('brand.tagline') }}</span>
          </div>
        </RouterLink>

        <h1 class="hero-title">
          企业级 AI 能力<br/>
          <span class="hero-gradient">统一接入与管理</span>
        </h1>
        <p class="hero-desc">
          从模型接入、调用测试到权限治理、使用分析，<br/>
          用一个平台完成企业 AI 能力的统一管理与稳定落地。
        </p>

        <div class="features">
          <div class="feature-item">
            <div class="feature-icon">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>
              </svg>
            </div>
            <div>
              <div class="feature-title">统一能力入口</div>
              <div class="feature-desc">覆盖文本、图像、音频、视频等多种 AI 场景</div>
            </div>
          </div>
          <div class="feature-item">
            <div class="feature-icon">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
              </svg>
            </div>
            <div>
              <div class="feature-title">企业级治理</div>
              <div class="feature-desc">组织隔离、权限分层、密钥管理与可控访问</div>
            </div>
          </div>
          <div class="feature-item">
            <div class="feature-icon">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>
              </svg>
            </div>
            <div>
              <div class="feature-title">可观测可运营</div>
              <div class="feature-desc">任务追踪、用量分析、精细计费与利润视图一体化</div>
            </div>
          </div>
        </div>

        <div class="stats-row">
          <div class="stat"><span class="stat-num">{{ t('brand.statModel') }}</span><span class="stat-label">模型能力</span></div>
          <div class="stat-divider"></div>
          <div class="stat"><span class="stat-num">{{ t('brand.statRbac') }}</span><span class="stat-label">权限体系</span></div>
          <div class="stat-divider"></div>
          <div class="stat"><span class="stat-num">{{ t('brand.statInsight') }}</span><span class="stat-label">运营分析</span></div>
        </div>
      </div>

      <!-- Mascot -->
      <div class="left-mascot">
        <div class="mascot-stage">
          <div ref="mascotWrap" class="mascot-wrap">
            <svg ref="mascotSvg" class="mascot-svg" viewBox="0 0 300 360" fill="none">
            <ellipse cx="150" cy="348" rx="70" ry="10" fill="rgba(0,0,0,0.05)"/>
            <path d="M88 55 C50 58,30 95,33 140 C35 175,30 215,35 255 C40 290,65 325,105 330 C135 333,165 333,195 330 C235 325,260 290,265 255 C270 215,265 175,267 140 C270 95,250 58,212 55 C195 52,170 46,150 46 C130 46,105 52,88 55Z" fill="#7c3aed"/>
            <path d="M105 65 C78 70,58 100,60 135 C62 165,55 195,62 225 C67 250,85 275,112 283 C130 288,142 282,146 265 C150 240,138 215,134 180 C130 140,138 105,122 75 C114 63,105 65,105 65Z" fill="#9f7aea" opacity="0.35"/>
            <ellipse cx="98" cy="57" rx="20" ry="16" fill="#7c3aed"/>
            <ellipse cx="98" cy="57" rx="12" ry="10" fill="#9f7aea" opacity="0.4"/>
            <ellipse cx="202" cy="57" rx="20" ry="16" fill="#7c3aed"/>
            <ellipse cx="202" cy="57" rx="12" ry="10" fill="#9f7aea" opacity="0.4"/>
            <g>
              <ellipse cx="118" cy="150" rx="20" ry="22" fill="white"/>
              <ellipse cx="182" cy="150" rx="20" ry="22" fill="white"/>
              <g ref="pupilsEl">
                <circle cx="121" cy="155" r="10" fill="#2D2640"/>
                <circle cx="185" cy="155" r="10" fill="#2D2640"/>
                <circle cx="125" cy="150" r="4" fill="white"/>
                <circle cx="189" cy="150" r="4" fill="white"/>
                <circle cx="117" cy="159" r="1.8" fill="white" opacity="0.4"/>
                <circle cx="181" cy="159" r="1.8" fill="white" opacity="0.4"/>
              </g>
            </g>
            <g ref="eyelidsEl" style="opacity:0;transition:opacity 0.35s ease">
              <ellipse cx="118" cy="150" rx="20" ry="22" fill="#7c3aed"/>
              <ellipse cx="182" cy="150" rx="20" ry="22" fill="#7c3aed"/>
              <path d="M100 153 Q118 166 136 153" stroke="white" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.4"/>
              <path d="M164 153 Q182 166 200 153" stroke="white" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.4"/>
            </g>
            <ellipse cx="86" cy="178" rx="14" ry="8" fill="#c4b5f0" opacity="0.3"/>
            <ellipse cx="214" cy="178" rx="14" ry="8" fill="#c4b5f0" opacity="0.3"/>
            <path ref="mouthEl" d="M128 200 Q150 218 172 200" stroke="white" stroke-width="3" stroke-linecap="round" fill="none" opacity="0.5"/>
            <g ref="handsEl">
              <ellipse cx="36" cy="248" rx="25" ry="19" fill="#5b21b6"/>
              <circle cx="20" cy="240" r="9" fill="#5b21b6"/>
              <circle cx="26" cy="232" r="8" fill="#5b21b6"/>
              <circle cx="36" cy="228" r="7.5" fill="#5b21b6"/>
              <circle cx="46" cy="232" r="7" fill="#5b21b6"/>
              <ellipse cx="264" cy="248" rx="25" ry="19" fill="#5b21b6"/>
              <circle cx="280" cy="240" r="9" fill="#5b21b6"/>
              <circle cx="274" cy="232" r="8" fill="#5b21b6"/>
              <circle cx="264" cy="228" r="7.5" fill="#5b21b6"/>
              <circle cx="254" cy="232" r="7" fill="#5b21b6"/>
            </g>
            <ellipse cx="118" cy="338" rx="24" ry="10" fill="#5b21b6"/>
            <ellipse cx="182" cy="338" rx="24" ry="10" fill="#5b21b6"/>
            </svg>
          </div>
        </div>
      </div>
      </div>
    </div>

    <!-- Right panel - login/register form -->
    <div class="login-right">
      <div class="login-card">
        <!-- Tab switch -->
        <div v-if="mode !== 'forgot'" class="tab-switch">
          <button :class="['tab-btn', { active: mode === 'login' }]" @click="mode = 'login'">登录</button>
          <button v-if="allowRegister" :class="['tab-btn', { active: mode === 'register' }]" @click="mode = 'register'">注册</button>
        </div>

        <!-- Login form -->
        <div v-if="mode === 'login'">
          <div class="card-header">
            <p class="card-subtitle">使用您的账号访问管理后台</p>
          </div>
          <el-form :model="form" @submit.prevent="handleLogin" class="login-form">
            <div class="form-field">
              <label class="field-label">邮箱或用户名</label>
              <el-input v-model="form.username" placeholder="输入邮箱或用户名" autocomplete="username" size="large">
                <template #prefix><el-icon><User /></el-icon></template>
              </el-input>
            </div>
            <div class="form-field">
              <label class="field-label">密码</label>
              <el-input v-model="form.password" :type="showPwd ? 'text' : 'password'" placeholder="输入密码"
                autocomplete="current-password" size="large" @keyup.enter="handleLogin">
                <template #prefix><el-icon><Lock /></el-icon></template>
                <template #suffix>
                  <el-icon class="pwd-toggle" @click="showPwd = !showPwd" style="cursor:pointer">
                    <View v-if="!showPwd" /><Hide v-else />
                  </el-icon>
                </template>
              </el-input>
            </div>
            <button type="button" class="login-btn" :disabled="loading" @click="handleLogin">
              <span v-if="!loading">登 录</span>
              <span v-else class="btn-loading-text"><span class="btn-spinner"></span> 登录中...</span>
            </button>
            <p class="forgot-hint">
              忘记密码？
              <button type="button" class="hint-link" @click="mode = 'forgot'">通过邮箱验证码重置</button>
            </p>
          </el-form>
        </div>

        <!-- Register form -->
        <div v-else-if="mode === 'register'">
          <div class="card-header register-card-header">
            <p class="card-subtitle">创建账号开始使用 AI 网关，组织账号请联系管理员创建。</p>
          </div>
          <div v-if="referralRef" class="referral-code-pill" aria-live="polite">
            <span>推广码</span>
            <strong>{{ referralRef }}</strong>
          </div>
          <div v-if="inviteRef" class="referral-code-pill invite" aria-live="polite">
            <span>邀请码<span v-if="inviteInfo?.inviter_username"> · {{ inviteInfo.inviter_username }}</span></span>
            <strong>{{ inviteRef }}</strong>
          </div>
          <el-form :model="regForm" class="login-form">
            <div class="form-field">
              <label class="field-label">用户名</label>
              <el-input v-model="regForm.username" placeholder="3-50 个字符" size="large">
                <template #prefix><el-icon><User /></el-icon></template>
              </el-input>
            </div>
            <div class="form-field">
              <label class="field-label">邮箱</label>
              <el-input v-model="regForm.email" placeholder="your@email.com" size="large" />
            </div>
            <div class="form-field">
              <label class="field-label">邮箱验证码</label>
              <div class="verify-row">
                <el-input v-model="regForm.verification_code" maxlength="6" placeholder="输入 6 位验证码" size="large"
                  @keyup.enter="handleRegister" />
                <button
                  type="button"
                  class="verify-btn"
                  :disabled="codeSending || registerCodeCooldown > 0"
                  @click="handleSendRegisterCode"
                >
                  <span v-if="codeSending">发送中...</span>
                  <span v-else-if="registerCodeCooldown > 0">{{ registerCodeCooldown }}s</span>
                  <span v-else>发送验证码</span>
                </button>
              </div>
            </div>
            <div class="form-field">
              <label class="field-label">密码</label>
              <el-input v-model="regForm.password" :type="showRegPwd ? 'text' : 'password'"
                placeholder="至少 8 位，含大小写和数字" size="large" @blur="registerPasswordTouched = true" @keyup.enter="handleRegister">
                <template #prefix><el-icon><Lock /></el-icon></template>
                <template #suffix>
                  <el-icon class="pwd-toggle" @click="showRegPwd = !showRegPwd" style="cursor:pointer">
                    <View v-if="!showRegPwd" /><Hide v-else />
                  </el-icon>
                </template>
              </el-input>
              <div class="pwd-rules">
                <span :class="passwordRuleClass(regForm.password, 'length', showRegisterPasswordError)">≥8位</span>
                <span :class="passwordRuleClass(regForm.password, 'uppercase', showRegisterPasswordError)">含大写</span>
                <span :class="passwordRuleClass(regForm.password, 'lowercase', showRegisterPasswordError)">含小写</span>
                <span :class="passwordRuleClass(regForm.password, 'number', showRegisterPasswordError)">含数字</span>
              </div>
              <p v-if="showRegisterPasswordError" class="field-error">{{ passwordRequirementText(registerPasswordIssues) }}</p>
            </div>
            <label class="legal-consent">
              <input v-model="acceptedRegisterLegal" type="checkbox" />
              <span>
                {{ t('login.legal.prefix') }}
                <RouterLink to="/terms" target="_blank">{{ t('legal.tabs.terms') }}</RouterLink>
                {{ t('login.legal.and') }}
                <RouterLink to="/privacy" target="_blank">{{ t('legal.tabs.privacy') }}</RouterLink>
              </span>
            </label>
            <button type="button" class="login-btn" :disabled="regLoading || !acceptedRegisterLegal" @click="handleRegister">
              <span v-if="!regLoading">注 册</span>
              <span v-else class="btn-loading-text"><span class="btn-spinner"></span> 注册中...</span>
            </button>
          </el-form>
        </div>

        <!-- Forgot password form -->
        <div v-else>
          <div class="card-header">
            <p class="card-subtitle">通过绑定邮箱验证身份并设置新密码</p>
          </div>
          <el-form :model="resetForm" class="login-form">
            <div class="form-field">
              <label class="field-label">邮箱</label>
              <el-input v-model="resetForm.email" placeholder="输入账号绑定邮箱" size="large">
                <template #prefix><el-icon><User /></el-icon></template>
              </el-input>
            </div>
            <div class="form-field">
              <label class="field-label">邮箱验证码</label>
              <div class="verify-row">
                <el-input v-model="resetForm.verification_code" maxlength="6" placeholder="输入 6 位验证码" size="large"
                  @keyup.enter="handleResetPassword" />
                <button
                  type="button"
                  class="verify-btn"
                  :disabled="resetCodeSending || resetCodeCooldown > 0"
                  @click="handleSendResetCode"
                >
                  <span v-if="resetCodeSending">发送中...</span>
                  <span v-else-if="resetCodeCooldown > 0">{{ resetCodeCooldown }}s</span>
                  <span v-else>发送验证码</span>
                </button>
              </div>
            </div>
            <div class="form-field">
              <label class="field-label">新密码</label>
              <el-input v-model="resetForm.new_password" :type="showResetPwd ? 'text' : 'password'"
                placeholder="至少 8 位，含大小写和数字" size="large" @blur="resetPasswordTouched = true" @keyup.enter="handleResetPassword">
                <template #prefix><el-icon><Lock /></el-icon></template>
                <template #suffix>
                  <el-icon class="pwd-toggle" @click="showResetPwd = !showResetPwd" style="cursor:pointer">
                    <View v-if="!showResetPwd" /><Hide v-else />
                  </el-icon>
                </template>
              </el-input>
              <div class="pwd-rules">
                <span :class="passwordRuleClass(resetForm.new_password, 'length', showResetPasswordError)">≥8位</span>
                <span :class="passwordRuleClass(resetForm.new_password, 'uppercase', showResetPasswordError)">含大写</span>
                <span :class="passwordRuleClass(resetForm.new_password, 'lowercase', showResetPasswordError)">含小写</span>
                <span :class="passwordRuleClass(resetForm.new_password, 'number', showResetPasswordError)">含数字</span>
              </div>
              <p v-if="showResetPasswordError" class="field-error">{{ passwordRequirementText(resetPasswordIssues) }}</p>
            </div>
            <div class="form-field">
              <label class="field-label">确认新密码</label>
              <el-input v-model="resetForm.confirm_password" type="password" placeholder="再次输入新密码"
                autocomplete="new-password" size="large" @keyup.enter="handleResetPassword">
                <template #prefix><el-icon><Lock /></el-icon></template>
              </el-input>
            </div>
            <button type="button" class="login-btn" :disabled="resetLoading" @click="handleResetPassword">
              <span v-if="!resetLoading">重置密码</span>
              <span v-else class="btn-loading-text"><span class="btn-spinner"></span> 提交中...</span>
            </button>
            <p class="forgot-hint">
              想起密码了？
              <button type="button" class="hint-link" @click="mode = 'login'">返回登录</button>
            </p>
          </el-form>
        </div>

      </div>

    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { User, Lock, View, Hide } from '@element-plus/icons-vue'
import { login, register, resetPassword, sendPasswordResetCode, sendRegisterCode, getRegisterStatus, resolveDistributionCode, resolveInviteCode } from '../api'
import { useUserStore } from '../stores/user'
import { setLanguage } from '../i18n'

const { t, locale } = useI18n()
const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const currentLang = computed(() => locale.value)

const allowRegister = ref(false)
const mode = ref('login')
const referralRef = ref('')
const inviteRef = ref('')
const inviteInfo = ref(null)
const acceptedRegisterLegal = ref(false)
let referralSyncId = 0
let inviteSyncId = 0

function toggleLang() {
  setLanguage(currentLang.value === 'zh' ? 'en' : 'zh')
}

function syncModeFromRoute() {
  const queryMode = String(route.query.mode || '')
  if (queryMode === 'register' && allowRegister.value) {
    mode.value = 'register'
    return
  }
  if (queryMode === 'login') {
    mode.value = 'login'
    return
  }
  if (!allowRegister.value && mode.value === 'register') {
    mode.value = 'login'
  }
}

watch([() => route.query.mode, allowRegister], syncModeFromRoute, { immediate: true })

async function setReferralRef(candidate, { fromRoute = false } = {}) {
  const syncId = ++referralSyncId
  const code = String(candidate || '').trim().toUpperCase()
  if (!code) {
    referralRef.value = ''
    sessionStorage.removeItem('register_ref_code')
    return
  }
  try {
    const res = await resolveDistributionCode(code)
    if (syncId !== referralSyncId) return
    if (res?.valid) {
      referralRef.value = code
      sessionStorage.setItem('register_ref_code', code)
      return
    }
    referralRef.value = ''
    sessionStorage.removeItem('register_ref_code')
    if (fromRoute) {
      const query = { ...route.query }
      delete query.ref
      router.replace({ path: route.path, query }).catch(() => {})
    }
  } catch {
    if (syncId !== referralSyncId) return
    referralRef.value = code
    sessionStorage.setItem('register_ref_code', code)
  }
}

async function syncReferralFromRoute({ includeSession = false } = {}) {
  const queryRef = String(route.query.ref || '').trim().toUpperCase()
  if (queryRef) {
    await setReferralRef(queryRef, { fromRoute: true })
    return
  }
  if (includeSession) {
    await setReferralRef(sessionStorage.getItem('register_ref_code') || '')
  }
}

watch(() => route.query.ref, () => {
  syncReferralFromRoute()
})

async function setInviteRef(candidate, { fromRoute = false } = {}) {
  const syncId = ++inviteSyncId
  const code = String(candidate || '').trim().toUpperCase()
  if (!code) {
    inviteRef.value = ''
    inviteInfo.value = null
    sessionStorage.removeItem('register_invite_code')
    return
  }
  try {
    const res = await resolveInviteCode(code)
    if (syncId !== inviteSyncId) return
    inviteRef.value = code
    inviteInfo.value = res || null
    sessionStorage.setItem('register_invite_code', code)
  } catch {
    if (syncId !== inviteSyncId) return
    inviteRef.value = ''
    inviteInfo.value = null
    sessionStorage.removeItem('register_invite_code')
    if (fromRoute) {
      const query = { ...route.query }
      delete query.invite
      router.replace({ path: route.path, query }).catch(() => {})
    }
  }
}

async function syncInviteFromRoute({ includeSession = false } = {}) {
  const queryInvite = String(route.query.invite || '').trim().toUpperCase()
  if (queryInvite) {
    await setInviteRef(queryInvite, { fromRoute: true })
    return
  }
  if (includeSession) {
    await setInviteRef(sessionStorage.getItem('register_invite_code') || '')
  }
}

watch(() => route.query.invite, () => {
  syncInviteFromRoute()
})

onMounted(async () => {
  try {
    const res = await getRegisterStatus()
    allowRegister.value = res.allow_register
  } catch {
    allowRegister.value = false
  }
  await syncReferralFromRoute({ includeSession: true })
  await syncInviteFromRoute({ includeSession: true })
})
const form = reactive({ username: '', password: '' })
const loading = ref(false)
const showPwd = ref(false)

const regForm = reactive({ username: '', email: '', verification_code: '', password: '' })
const regLoading = ref(false)
const showRegPwd = ref(false)
const codeSending = ref(false)
const registerCodeCooldown = ref(0)
const registerPasswordTouched = ref(false)
const registerSubmitAttempted = ref(false)
let registerCodeTimer = null
const resetForm = reactive({ email: '', verification_code: '', new_password: '', confirm_password: '' })
const resetLoading = ref(false)
const resetCodeSending = ref(false)
const resetCodeCooldown = ref(0)
const showResetPwd = ref(false)
const resetPasswordTouched = ref(false)
const resetSubmitAttempted = ref(false)
let resetCodeTimer = null

const PASSWORD_RULES = [
  { key: 'length', label: '至少 8 位', test: value => String(value || '').length >= 8 },
  { key: 'uppercase', label: '大写字母', test: value => /[A-Z]/.test(String(value || '')) },
  { key: 'lowercase', label: '小写字母', test: value => /[a-z]/.test(String(value || '')) },
  { key: 'number', label: '数字', test: value => /[0-9]/.test(String(value || '')) },
]
const registerPasswordIssues = computed(() => passwordIssues(regForm.password))
const resetPasswordIssues = computed(() => passwordIssues(resetForm.new_password))
const showRegisterPasswordError = computed(() => {
  return Boolean(regForm.password && registerPasswordIssues.value.length && (registerPasswordTouched.value || registerSubmitAttempted.value))
})
const showResetPasswordError = computed(() => {
  return Boolean(resetForm.new_password && resetPasswordIssues.value.length && (resetPasswordTouched.value || resetSubmitAttempted.value))
})

// Mascot animation
const mascotWrap = ref(null)
const mascotSvg = ref(null)
const pupilsEl = ref(null)
const eyelidsEl = ref(null)
const handsEl = ref(null)
const mouthEl = ref(null)
let mascotMode = 'idle'

function onMouseMove(e) {
  if (mascotMode === 'hiding' || !mascotSvg.value) return
  const r = mascotSvg.value.getBoundingClientRect()
  const cx = r.left + r.width * 0.5, cy = r.top + r.height * 0.38
  const dx = e.clientX - cx, dy = e.clientY - cy
  const a = Math.atan2(dy, dx), d = Math.sqrt(dx * dx + dy * dy), s = Math.min(d / 250, 1)
  if (pupilsEl.value) {
    pupilsEl.value.style.transform = `translate(${(Math.cos(a) * 8 * s).toFixed(1)}px,${(Math.sin(a) * 5 * s).toFixed(1)}px)`
  }
}
function mascotIdle() {
  mascotMode = 'idle'
  if (mascotWrap.value) mascotWrap.value.style.cssText = ''
  if (eyelidsEl.value) eyelidsEl.value.style.opacity = '0'
  if (handsEl.value) handsEl.value.style.transform = ''
  if (mouthEl.value) mouthEl.value.setAttribute('d', 'M128 200 Q150 218 172 200')
}
function mascotWatch() {
  mascotMode = 'watching'
  if (mascotWrap.value) { mascotWrap.value.style.animation = 'none'; mascotWrap.value.style.transform = 'rotate(5deg) translateX(5px)' }
  if (eyelidsEl.value) eyelidsEl.value.style.opacity = '0'
  if (mouthEl.value) mouthEl.value.setAttribute('d', 'M130 202 Q150 214 170 202')
}
function mascotHide() {
  mascotMode = 'hiding'
  if (mascotWrap.value) { mascotWrap.value.style.animation = 'none'; mascotWrap.value.style.transform = 'rotate(12deg) translateX(10px)' }
  if (eyelidsEl.value) eyelidsEl.value.style.opacity = '1'
  if (handsEl.value) handsEl.value.style.transform = 'translateY(-70px)'
  if (pupilsEl.value) pupilsEl.value.style.transform = 'translate(0,0)'
  if (mouthEl.value) mouthEl.value.setAttribute('d', 'M132 205 Q150 198 168 205')
}
function mascotPeek() {
  mascotMode = 'peeking'
  if (mascotWrap.value) { mascotWrap.value.style.animation = 'none'; mascotWrap.value.style.transform = 'rotate(8deg) translateX(7px)' }
  if (eyelidsEl.value) eyelidsEl.value.style.opacity = '0'
  if (handsEl.value) handsEl.value.style.transform = 'translateY(-55px)'
  if (mouthEl.value) mouthEl.value.setAttribute('d', 'M128 200 Q150 216 172 200')
}

// Bind focus/blur to input fields for mascot reactions
function bindMascotInputs() {
  setTimeout(() => {
    document.querySelectorAll('.login-form input').forEach(inp => {
      if (inp._mascotBound) return
      inp._mascotBound = true
      inp.addEventListener('focus', () => inp.type === 'password' ? mascotHide() : mascotWatch())
      inp.addEventListener('blur', () => mascotIdle())
    })
  }, 100)
}

watch(mode, () => { mascotIdle(); bindMascotInputs() })
watch(showPwd, (v) => v ? mascotPeek() : mascotHide())
watch(showRegPwd, (v) => v ? mascotPeek() : mascotHide())
watch(showResetPwd, (v) => v ? mascotPeek() : mascotHide())

onMounted(() => {
  document.addEventListener('mousemove', onMouseMove)
  mascotIdle()
  bindMascotInputs()
})
onUnmounted(() => {
  document.removeEventListener('mousemove', onMouseMove)
  if (registerCodeTimer) clearInterval(registerCodeTimer)
  if (resetCodeTimer) clearInterval(resetCodeTimer)
})

function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || '').trim())
}

function normalizeValidationMessage(message) {
  return String(message || '')
    .replace(/^Value error,\s*/i, '')
    .replace(/^String should have at least 8 characters$/i, '密码长度至少 8 位')
}

function getValidationErrorMessage(data) {
  const detail = data?.detail
  if (Array.isArray(detail)) {
    const item = detail.find(entry => entry?.msg) || detail[0]
    return normalizeValidationMessage(item?.msg)
  }
  return normalizeValidationMessage(detail || data?.error?.message)
}

function passwordIssues(password) {
  return PASSWORD_RULES.filter(rule => !rule.test(password))
}

function passwordRuleClass(password, key, shouldHighlight = false) {
  const rule = PASSWORD_RULES.find(item => item.key === key)
  const ok = rule ? rule.test(password) : false
  return ['rule', ok ? 'ok' : '', shouldHighlight && !ok ? 'missing' : '']
}

function passwordRequirementText(issues) {
  const list = Array.isArray(issues) ? issues : []
  if (!list.length) return ''
  return `密码还缺：${list.map(item => item.label).join('、')}`
}

function passwordRequirementMessage(issues) {
  const detail = passwordRequirementText(issues)
  return detail ? `${detail}。请使用至少 8 位，并同时包含大写字母、小写字母和数字。` : ''
}

function getApiErrorMessage(err, fallback) {
  const status = err?.response?.status
  const validationMessage = getValidationErrorMessage(err?.response?.data)
  if (err?.code === 'ECONNABORTED') return '请求超时，请稍后重试'
  if (status === 422) return validationMessage || fallback || '提交内容不符合要求，请检查后重试'
  if (status === 400) return String(err?.response?.data?.error?.message || err?.response?.data?.detail || fallback || '请求参数有误，请检查后重试')
  if (status === 401) return String(err?.response?.data?.error?.message || err?.response?.data?.detail || '邮箱/用户名或密码错误')
  if (status === 403) return String(err?.response?.data?.error?.message || err?.response?.data?.detail || '当前账号没有权限执行这个操作')
  if (status === 404) return '当前接口不存在，请刷新页面后重试'
  if (status === 405) return '当前接口暂不可用，请刷新页面后重试；如果仍然出现，请联系管理员检查后端服务是否已更新'
  if (status === 429) return String(err?.response?.data?.error?.message || err?.response?.data?.detail || '操作过于频繁，请稍后重试')
  if (status >= 500) return String(err?.response?.data?.error?.message || err?.response?.data?.detail || '服务暂时异常，请稍后重试')

  return String(
    err?.response?.data?.error?.message
    || err?.response?.data?.detail
    || (typeof err?.response?.data === 'string' ? err.response.data : '')
    || err?.message
    || fallback
    || '请求失败'
  )
}

async function getDeviceFingerprintHash() {
  const parts = [
    navigator.userAgent || '',
    navigator.language || '',
    Intl.DateTimeFormat().resolvedOptions().timeZone || '',
    `${screen.width || 0}x${screen.height || 0}x${screen.colorDepth || 0}`,
    String(navigator.hardwareConcurrency || ''),
    String(navigator.deviceMemory || ''),
  ]
  const payload = parts.join('|')
  try {
    const bytes = new TextEncoder().encode(payload)
    const digest = await crypto.subtle.digest('SHA-256', bytes)
    return Array.from(new Uint8Array(digest)).map(byte => byte.toString(16).padStart(2, '0')).join('')
  } catch {
    let hash = 0
    for (let i = 0; i < payload.length; i += 1) {
      hash = ((hash << 5) - hash) + payload.charCodeAt(i)
      hash |= 0
    }
    return `fallback:${Math.abs(hash).toString(16)}`
  }
}

function startRegisterCodeCooldown(seconds) {
  registerCodeCooldown.value = Math.max(0, Number(seconds) || 60)
  if (registerCodeTimer) clearInterval(registerCodeTimer)
  registerCodeTimer = setInterval(() => {
    if (registerCodeCooldown.value <= 1) {
      registerCodeCooldown.value = 0
      clearInterval(registerCodeTimer)
      registerCodeTimer = null
      return
    }
    registerCodeCooldown.value -= 1
  }, 1000)
}

function startResetCodeCooldown(seconds) {
  resetCodeCooldown.value = Math.max(0, Number(seconds) || 60)
  if (resetCodeTimer) clearInterval(resetCodeTimer)
  resetCodeTimer = setInterval(() => {
    if (resetCodeCooldown.value <= 1) {
      resetCodeCooldown.value = 0
      clearInterval(resetCodeTimer)
      resetCodeTimer = null
      return
    }
    resetCodeCooldown.value -= 1
  }, 1000)
}

async function handleLogin() {
  if (!form.username || !form.password) return ElMessage.warning('请输入邮箱或用户名和密码')
  loading.value = true
  try {
    const res = await login({ ...form, username: form.username.trim() }, { suppressErrorMessage: true })
    userStore.setToken(res.access_token)
    await userStore.fetchUser()
    router.push('/dashboard')
  } catch (e) {
    ElMessage.error(getApiErrorMessage(e, '登录失败，请稍后重试'))
  } finally {
    loading.value = false
  }
}

async function handleSendResetCode() {
  const email = resetForm.email.trim()
  if (!email) return ElMessage.warning('请输入邮箱')
  if (!isValidEmail(email)) return ElMessage.warning('请输入正确的邮箱地址')

  resetCodeSending.value = true
  try {
    const res = await sendPasswordResetCode({ email }, { suppressErrorMessage: true })
    startResetCodeCooldown(res?.cooldown_seconds || 60)
    ElMessage.success(res?.message || '验证码已发送，请查收邮箱')
  } catch (err) {
    const msg = getApiErrorMessage(err, '验证码发送失败，请稍后重试')
    if (err?.response?.status === 400) {
      ElMessage.warning(msg)
      return
    }
    ElMessage.error(msg)
  } finally {
    resetCodeSending.value = false
  }
}

async function handleSendRegisterCode() {
  const email = regForm.email.trim()
  if (!email) return ElMessage.warning('请输入邮箱')
  if (!isValidEmail(email)) return ElMessage.warning('请输入正确的邮箱地址')

  codeSending.value = true
  try {
    const res = await sendRegisterCode({ email }, { suppressErrorMessage: true })
    startRegisterCodeCooldown(res?.cooldown_seconds || 60)
    ElMessage.success(res?.message || '验证码已发送，请查收邮箱')
  } catch (err) {
    const msg = getApiErrorMessage(err, '验证码发送失败，请稍后重试')
    if (err?.response?.status === 400) {
      ElMessage.warning(msg)
      return
    }
    ElMessage.error(msg)
  } finally {
    codeSending.value = false
  }
}

async function handleResetPassword() {
  resetSubmitAttempted.value = true
  const email = resetForm.email.trim()
  if (!email || !resetForm.verification_code || !resetForm.new_password || !resetForm.confirm_password) {
    return ElMessage.warning('请填写邮箱、验证码和新密码')
  }
  if (!isValidEmail(email)) return ElMessage.warning('请输入正确的邮箱地址')
  if (resetPasswordIssues.value.length) {
    resetPasswordTouched.value = true
    return ElMessage.warning(passwordRequirementMessage(resetPasswordIssues.value))
  }
  if (resetForm.new_password !== resetForm.confirm_password) return ElMessage.error('两次输入的新密码不一致')

  resetLoading.value = true
  try {
    const res = await resetPassword({
      email,
      verification_code: resetForm.verification_code,
      new_password: resetForm.new_password,
    }, { suppressErrorMessage: true })
    ElMessage.success(res?.message || '密码已重置，请使用新密码登录')
    form.username = ''
    form.password = ''
    Object.assign(resetForm, { email: '', verification_code: '', new_password: '', confirm_password: '' })
    resetPasswordTouched.value = false
    resetSubmitAttempted.value = false
    resetCodeCooldown.value = 0
    if (resetCodeTimer) {
      clearInterval(resetCodeTimer)
      resetCodeTimer = null
    }
    mode.value = 'login'
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err, '密码重置失败，请稍后重试'))
  } finally {
    resetLoading.value = false
  }
}

async function handleRegister() {
  registerSubmitAttempted.value = true
  if (!regForm.username || !regForm.email || !regForm.verification_code || !regForm.password) {
    return ElMessage.warning('请填写用户名、邮箱、验证码和密码')
  }
  const email = regForm.email.trim()
  if (!isValidEmail(email)) return ElMessage.warning('请输入正确的邮箱地址')
  if (!/^\d{6}$/.test(String(regForm.verification_code || '').trim())) {
    return ElMessage.warning('邮箱验证码必须是 6 位数字')
  }
  if (registerPasswordIssues.value.length) {
    registerPasswordTouched.value = true
    return ElMessage.warning(passwordRequirementMessage(registerPasswordIssues.value))
  }
  if (!acceptedRegisterLegal.value) {
    return ElMessage.warning(t('login.messages.acceptLegal'))
  }
  regLoading.value = true
  try {
    if (!referralRef.value && route.query.ref) {
      await syncReferralFromRoute()
    }
    if (!inviteRef.value && route.query.invite) {
      await syncInviteFromRoute()
    }
    const deviceFingerprintHash = await getDeviceFingerprintHash()
    await register({
      username: regForm.username.trim(),
      password: regForm.password,
      email,
      verification_code: regForm.verification_code.trim(),
      ref_code: referralRef.value || undefined,
      invite_code: inviteRef.value || undefined,
      device_fingerprint_hash: deviceFingerprintHash,
      accepted_terms: true,
      accepted_privacy: true,
      legal_versions: {
        terms: 'v0.3',
        privacy: 'v0.3',
      },
    }, { suppressErrorMessage: true })
    ElMessage.success('注册成功')
    mode.value = 'login'
    form.username = regForm.username.trim()
    form.password = ''
    Object.assign(regForm, { username: '', email: '', verification_code: '', password: '' })
    acceptedRegisterLegal.value = false
    registerPasswordTouched.value = false
    registerSubmitAttempted.value = false
    registerCodeCooldown.value = 0
    if (registerCodeTimer) {
      clearInterval(registerCodeTimer)
      registerCodeTimer = null
    }
    referralRef.value = ''
    inviteRef.value = ''
    inviteInfo.value = null
    sessionStorage.removeItem('register_ref_code')
    sessionStorage.removeItem('register_invite_code')
  } catch (err) {
    ElMessage.error(getApiErrorMessage(err, '注册失败，请检查信息后重试'))
  } finally {
    regLoading.value = false
  }
}
</script>

<style scoped>
.login-page {
  position: relative;
  display: flex;
  min-height: 100vh;
  background: #fff;
}

.login-lang-toggle {
  position: fixed;
  top: 18px;
  right: 18px;
  z-index: 20;
  height: 34px;
  min-width: 42px;
  padding: 0 10px;
  border: 1px solid rgba(226, 232, 240, 0.9);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.92);
  color: #475569;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
}
.login-lang-toggle:hover {
  border-color: #7c3aed;
  color: #6d28d9;
}

/* ── Left panel ── */
.login-left {
  flex: 1;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  min-height: 100vh;
}

.left-bg {
  position: absolute;
  inset: 0;
  background:
    linear-gradient(135deg, rgba(124,58,237,0.28) 0%, rgba(109,40,217,0.18) 50%, rgba(124,58,237,0.22) 100%);
}
.left-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(124,58,237,0.06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(124,58,237,0.06) 1px, transparent 1px);
  background-size: 60px 60px;
  mask-image: radial-gradient(ellipse 80% 70% at 50% 50%, black 20%, transparent 80%);
}
.left-orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(80px);
  animation: float 10s ease-in-out infinite;
}
.left-orb-1 {
  width: 500px; height: 500px;
  background: radial-gradient(circle, rgba(124,58,237,0.35), transparent 70%);
  top: -10%; left: -10%;
}
.left-orb-2 {
  width: 400px; height: 400px;
  background: radial-gradient(circle, rgba(109,40,217,0.25), transparent 70%);
  bottom: -5%; right: -5%;
  animation-delay: -5s;
}
.left-orb-3 {
  width: 250px; height: 250px;
  background: radial-gradient(circle, rgba(139,92,246,0.2), transparent 70%);
  top: 40%; left: 50%;
  animation-delay: -3s;
}

@keyframes float {
  0%, 100% { transform: translateY(0) scale(1); }
  50% { transform: translateY(-20px) scale(1.02); }
}

.left-inner {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 32px;
  padding: 48px 44px;
  max-width: 860px;
  width: 100%;
}
.left-content {
  flex: 1.2;
  min-width: 0;
}

/* Mascot */
.left-mascot {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2;
}
.mascot-stage {
  position: relative;
  width: min(100%, 320px);
}
.mascot-wrap {
  width: 100%;
  max-width: 320px;
  transition: transform 0.5s cubic-bezier(0.34,1.56,0.64,1);
  animation: mascot-float 3.5s ease-in-out infinite;
}
.mascot-svg { width: 100%; height: auto; display: block; }
.mascot-wrap g[ref="handsEl"], .mascot-wrap g { transition: transform 0.4s cubic-bezier(0.34,1.56,0.64,1); }
@keyframes mascot-float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-8px); }
}

/* Brand */
.brand-logo {
  display: flex;
  align-items: center;
  gap: 14px;
  width: max-content;
  max-width: 100%;
  margin-bottom: 48px;
  border-radius: 14px;
  color: inherit;
  text-decoration: none;
  transition: opacity 0.2s ease;
}
.brand-logo:hover,
.brand-logo:focus-visible {
  opacity: 0.86;
  outline: none;
}
.brand-logo:focus-visible {
  box-shadow: 0 0 0 3px rgba(124, 58, 237, 0.22);
}
.brand-icon {
  width: 48px; height: 48px;
  border-radius: 14px;
  overflow: hidden;
  backdrop-filter: blur(10px);
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.brand-logo:hover .brand-icon,
.brand-logo:focus-visible .brand-icon {
  box-shadow: 0 12px 28px rgba(91, 33, 182, 0.18);
}
.brand-icon-img {
  display: block;
  width: 100%;
  height: 100%;
}
.brand-name {
  display: block;
  font-family: 'Outfit', sans-serif;
  font-weight: 800;
  font-size: 20px;
  color: #1a1a1a;
  letter-spacing: -0.02em;
}
.brand-tagline {
  display: block;
  margin-top: 2px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: #999;
  letter-spacing: 0.04em;
}

/* Hero */
.hero-title {
  font-family: 'Outfit', sans-serif;
  font-weight: 800;
  font-size: 42px;
  line-height: 1.15;
  color: #1a1a1a;
  margin: 0 0 20px 0;
  letter-spacing: -0.03em;
}
.hero-gradient {
  background: linear-gradient(135deg, #9f7aea, #6d28d9);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}
.hero-desc {
  font-family: 'Outfit', sans-serif;
  font-size: 15px;
  line-height: 1.7;
  color: #555;
  margin: 0 0 34px 0;
}

/* Features */
.features {
  display: flex;
  flex-direction: column;
  gap: 20px;
  margin-bottom: 40px;
}
.feature-item {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}
.feature-icon {
  width: 40px; height: 40px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: rgba(0,0,0,0.02);
  border: 1px solid #ebebeb;
  color: #7c3aed;
  flex-shrink: 0;
}
.feature-title {
  font-family: 'Outfit', sans-serif;
  font-weight: 600;
  font-size: 14px;
  color: #1a1a1a;
  margin-bottom: 2px;
}
.feature-desc {
  font-family: 'Outfit', sans-serif;
  font-size: 12px;
  color: #999;
}

/* Stats */
.stats-row {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 20px 24px;
  background: rgba(0,0,0,0.02);
  border: 1px solid #ebebeb;
  border-radius: 14px;
  backdrop-filter: blur(10px);
}
.login-page.is-en .stats-row {
  gap: 18px;
  padding: 20px 20px;
}
.stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  flex: 1;
  min-width: 0;
}
.stat-num {
  font-family: 'Outfit', sans-serif;
  font-weight: 800;
  font-size: 28px;
  color: #7c3aed;
  line-height: 1;
}
.stat-label {
  font-size: 11px;
  color: #999;
  margin-top: 4px;
  font-family: 'Outfit', sans-serif;
  line-height: 1.35;
  text-align: center;
}
.login-page.is-en .stat-num {
  font-size: 26px;
}
.login-page.is-en .stat-label {
  font-size: 10.5px;
  white-space: nowrap;
}
.stat-divider {
  width: 1px;
  height: 32px;
  background: #ebebeb;
}

/* ── Right panel ── */
.login-right {
  width: 480px;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  background: #fff;
  border-left: 1px solid #ebebeb;
  position: relative;
}

.login-card {
  width: 100%;
  max-width: 360px;
  padding: 0 40px;
}
.login-page.is-en .login-card {
  max-width: 396px;
  padding: 0 34px;
}

.card-header {
  margin-bottom: 36px;
}
.register-card-header {
  margin: -10px 0 18px;
}
.card-title {
  font-family: 'Outfit', sans-serif;
  font-weight: 700;
  font-size: 28px;
  color: #1a1a1a;
  margin: 0 0 8px 0;
}
.card-subtitle {
  font-size: 13px;
  color: #999;
  margin: 0;
  font-family: 'Outfit', sans-serif;
}

.login-form {
  display: flex;
  flex-direction: column;
}

.form-field {
  margin-bottom: 20px;
}
.verify-row {
  display: grid;
  grid-template-columns: 1fr 118px;
  gap: 10px;
}
.verify-btn {
  height: 42px;
  border: 1px solid rgba(124,58,237,0.18);
  border-radius: 10px;
  background: rgba(124,58,237,0.08);
  color: #6d28d9;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.2s;
  font-family: 'Outfit', sans-serif;
}
.verify-btn:hover {
  background: rgba(124,58,237,0.14);
  border-color: rgba(124,58,237,0.28);
}
.verify-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.field-label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: #555;
  margin-bottom: 8px;
  font-family: 'Outfit', sans-serif;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.login-form :deep(.el-input__wrapper) {
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 0 0 1px #ebebeb inset;
  padding: 2px 14px;
  transition: all 0.2s;
}
.login-form :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px #d5d5d5 inset;
}
.login-form :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1.5px rgba(124,58,237,0.4) inset;
}
.login-form :deep(.el-input__inner) {
  height: 42px;
  font-size: 14px;
  color: #1a1a1a;
  font-family: 'Outfit', sans-serif;
}
.login-form :deep(.el-input__inner::placeholder) {
  color: #999;
}
.login-form :deep(.el-input__prefix) {
  color: #999;
}

.pwd-toggle {
  font-size: 16px;
  color: #999;
  transition: color 0.2s;
}
.pwd-toggle:hover {
  color: #555;
}

.login-btn {
  width: 100%;
  height: 46px;
  margin-top: 8px;
  border: none;
  border-radius: 10px;
  background: linear-gradient(135deg, #9f7aea, #7c3aed);
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.25s;
  font-family: 'Outfit', sans-serif;
  letter-spacing: 0.04em;
}
.login-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 16px rgba(124,58,237,0.25);
}
.login-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.btn-loading-text {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
.btn-spinner {
  width: 14px; height: 14px;
  border: 2px solid rgba(0,0,0,0.2);
  border-top-color: #000;
  border-radius: 50%;
  animation: spin 0.6s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.forgot-hint {
  margin-top: 24px;
  font-size: 12px;
  color: #999;
  text-align: center;
  line-height: 1.6;
  font-family: 'Outfit', sans-serif;
}
.hint-link {
  border: none;
  background: transparent;
  color: #6d28d9;
  font: inherit;
  font-weight: 700;
  cursor: pointer;
  padding: 0;
}
.hint-link:hover {
  color: #4c1d95;
  text-decoration: underline;
}

.referral-code-pill {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: -8px 0 18px;
  padding: 10px 12px;
  border: 1px solid rgba(124, 58, 237, 0.2);
  border-radius: 10px;
  background: rgba(124, 58, 237, 0.08);
  color: #6d28d9;
  font-size: 12px;
  font-weight: 700;
}
.referral-code-pill strong {
  color: #3b0764;
  font-family: 'JetBrains Mono', monospace;
  font-size: 13px;
  letter-spacing: 0;
}
.referral-code-pill.invite {
  border-color: rgba(16, 185, 129, 0.24);
  background: rgba(16, 185, 129, 0.08);
  color: #047857;
}
.referral-code-pill.invite strong {
  color: #064e3b;
}

/* Password rules */
.pwd-rules {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}
.login-page.is-en .pwd-rules {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-top: 12px;
}
.rule {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  background: rgba(0,0,0,0.02);
  color: #999;
  border: 1px solid #ebebeb;
  font-family: 'JetBrains Mono', monospace;
  transition: all 0.2s;
}
.login-page.is-en .rule {
  min-height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 6px 6px;
  line-height: 1.15;
  text-align: center;
  white-space: normal;
}
.rule.ok {
  background: rgba(16,185,129,0.12);
  color: #10b981;
  border-color: rgba(16,185,129,0.3);
}
.rule.missing {
  background: rgba(248,113,113,0.1);
  color: #dc2626;
  border-color: rgba(248,113,113,0.38);
}
.field-error {
  margin: 7px 0 0;
  font-size: 12px;
  line-height: 1.5;
  color: #dc2626;
}
.legal-consent {
  display: grid;
  grid-template-columns: 16px 1fr;
  gap: 8px;
  align-items: flex-start;
  margin: -2px 0 14px;
  color: #666;
  font-size: 12px;
  line-height: 1.65;
}
.legal-consent input {
  width: 14px;
  height: 14px;
  margin-top: 3px;
  accent-color: #7c3aed;
}
.legal-consent a {
  color: #6d28d9;
  font-weight: 700;
  text-decoration: none;
}
.legal-consent a:hover {
  text-decoration: underline;
}

/* Tab switch */
.tab-switch {
  display: flex;
  gap: 0;
  margin-bottom: 28px;
  background: #fff;
  border-radius: 10px;
  padding: 3px;
  border: 1px solid #ebebeb;
}
.tab-btn {
  flex: 1;
  height: 36px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #999;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  font-family: 'Outfit', sans-serif;
  transition: all 0.2s;
}
.tab-btn.active {
  background: #f0f0f2;
  color: #1a1a1a;
}

/* API Key dialog */
.key-notice { padding: 4px 0; }
.key-warn {
  font-size: 13px;
  color: #f59e0b;
  margin-bottom: 16px;
  line-height: 1.6;
}
.key-box {
  display: flex;
  align-items: center;
  gap: 10px;
  background: #fff;
  border: 1px solid #ebebeb;
  border-radius: 8px;
  padding: 12px 16px;
}
.key-text {
  flex: 1;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #7c3aed;
  word-break: break-all;
}

/* ── Responsive ── */
@media (max-width: 1100px) {
  .left-inner { flex-direction: column; gap: 24px; }
  .left-mascot { width: 100%; }
  .mascot-stage {
    width: min(100%, 600px);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 20px;
  }
  .mascot-wrap { max-width: 240px; }
}
@media (max-width: 960px) {
  .login-page {
    flex-direction: column;
  }
  .login-left {
    min-height: auto;
    padding: 40px 20px;
  }
  .left-inner { padding: 16px; }
  .left-content {
    padding: 24px;
  }
  .mascot-wrap { max-width: 200px; }
  .hero-title {
    font-size: 28px;
  }
  .features {
    display: none;
  }
  .login-right {
    width: 100%;
    min-height: auto;
    border-left: none;
    border-top: 1px solid rgba(0,0,0,0.02);
    padding: 40px 20px;
  }
  .login-card {
    padding: 0 20px;
  }
  .verify-row {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 480px) {
  .hero-title { font-size: 24px; }
  .stats-row { gap: 12px; padding: 16px; }
  .stat-num { font-size: 22px; }
  .login-page.is-en .stat-label {
    font-size: 9.5px;
    white-space: normal;
  }
  .brand-logo { margin-bottom: 32px; }
}
</style>
