import axios from 'axios'
import { ElMessage } from 'element-plus'
import { tt } from '../i18n/runtime'
import { formatServerDateTime } from '../utils/datetime'
import { getAcceptLanguageHeader } from '../utils/language'
import { recordServiceFailure, recordServiceSuccess } from '../utils/service-status'
import { withDeploymentPrefix } from '../utils/deployment-url'

const DEFAULT_TIMEOUT = 60000
const MODEL_LIST_TIMEOUT = 90000
const MODEL_OP_TIMEOUT = 180000
const BULK_MODEL_OP_TIMEOUT = 300000
const ERROR_TOAST_DEDUPE_MS = 3000

const api = axios.create({ baseURL: '/api', timeout: DEFAULT_TIMEOUT })
let authRedirecting = false
let lastErrorToast = { message: '', shownAt: 0 }

function showErrorMessage(message) {
  const normalized = String(message || '请求失败')
  const ts = Date.now()
  if (normalized === lastErrorToast.message && ts - lastErrorToast.shownAt < ERROR_TOAST_DEDUPE_MS) {
    return
  }
  lastErrorToast = { message: normalized, shownAt: ts }
  ElMessage.error(normalized)
}

function getServerErrorMessage(data) {
  const detail = data?.detail
  if (Array.isArray(detail)) {
    const item = detail.find(entry => entry?.msg) || detail[0]
    const message = String(item?.msg || '').replace(/^Value error,\s*/i, '')
    if (message) return message
  }
  if (detail && typeof detail === 'object') {
    return detail.message || detail.error?.message || ''
  }
  return data?.error?.message
    || (typeof detail === 'string' ? detail : '')
    || (typeof data === 'string' ? data : '')
}

function redirectToLogin(message, options = {}) {
  const { isLoginRequest = false } = options
  localStorage.removeItem('token')
  if (!isLoginRequest && !authRedirecting) {
    authRedirecting = true
    ElMessage.warning(message || '登录已失效，请重新登录')
  }
  window.location.hash = '#/login'
}

function getFriendlyErrorMessage(err, fallback) {
  const status = err?.response?.status
  const serverMessage = getServerErrorMessage(err?.response?.data)
  if (err?.code === 'ECONNABORTED') {
    return tt('请求超时，请稍后重试')
  }
  if (!err?.response && /network|failed to fetch|load failed/i.test(String(err?.message || ''))) {
    return tt('网络连接异常，请检查当前网络后重试')
  }
  if (status === 400) return tt(serverMessage || fallback || '请求参数有误，请检查后重试')
  if (status === 422) return tt(serverMessage || fallback || '提交内容不符合要求，请检查后重试')
  if (status === 401) return tt(serverMessage || '登录已失效，请重新登录')
  if (status === 403) return tt(serverMessage || '当前账号没有权限执行这个操作')
  if (status === 404) return tt(serverMessage || fallback || '请求的接口或资源不存在，请刷新页面后重试')
  if (status === 405) return tt('当前接口暂不可用，请刷新页面后重试；如果仍然出现，请联系管理员检查后端服务是否已更新')
  if (status === 409) return tt(serverMessage || fallback || '当前资源已被使用，不能删除或修改')
  if (status === 413) return tt('上传文件过大，请压缩后重试')
  if (status === 415) return tt('文件格式不支持，请更换文件后重试')
  if (status === 429) return tt(serverMessage || '操作过于频繁，请稍后重试')
  if (status >= 500) return tt(serverMessage || '服务暂时异常，请稍后重试')

  const raw = serverMessage
    || err?.message
    || fallback
    || '请求失败'
  const normalized = String(raw || '')
  if (/timeout/i.test(normalized)) {
    return tt('请求超时，慢模型可能需要更久处理，请稍后重试')
  }
  if (/^Request failed with status code \d+$/i.test(normalized)) {
    return tt(fallback || '请求失败，请稍后重试')
  }
  return tt(normalized)
}

export function getApiErrorMessage(err, fallback = '请求失败') {
  return getFriendlyErrorMessage(err, fallback)
}

api.interceptors.request.use(config => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  config.headers['Accept-Language'] = getAcceptLanguageHeader()
  return config
})

api.interceptors.response.use(
  res => {
    recordServiceSuccess()
    if (String(res.config?.url || '').includes('/auth/login')) {
      authRedirecting = false
    }
    return res.data
  },
  err => {
    const status = err.response?.status
    const suppressErrorMessage = Boolean(err.config?.suppressErrorMessage)
    const msg = getFriendlyErrorMessage(err, '请求失败')
    const serviceStatusShown = recordServiceFailure(err)
    if (status === 401) {
      const isLoginRequest = String(err.config?.url || '').includes('/auth/login')
      if (!isLoginRequest) {
        redirectToLogin(msg, { isLoginRequest })
      } else if (!suppressErrorMessage) {
        showErrorMessage(msg || '请求失败')
      }
    } else if (status === 403) {
      // 权限不足：不弹全局提示，由调用方自行处理
    } else if (!suppressErrorMessage && !serviceStatusShown) {
      showErrorMessage(msg)
    }
    return Promise.reject(err)
  }
)

export default api

async function getResponseErrorMessage(response, fallback) {
  try {
    const contentType = response.headers.get('content-type') || ''
    if (contentType.includes('application/json')) {
      const data = await response.clone().json()
      return getFriendlyErrorMessage({ response: { status: response.status, data } }, fallback)
    }
    const text = await response.clone().text()
    return getFriendlyErrorMessage({ response: { status: response.status, data: text } }, fallback)
  } catch (e) {
    return getFriendlyErrorMessage({ response: { status: response.status } }, fallback)
  }
}

export async function ensureResponseOk(response, fallback = '请求失败', options = {}) {
  if (response.ok) {
    recordServiceSuccess()
    return response
  }
  const msg = await getResponseErrorMessage(response, fallback)
  recordServiceFailure({
    response: {
      status: response.status,
      headers: response.headers,
      data: { error: { message: msg } },
    },
  })
  if (response.status === 401 && options.redirectOnUnauthorized !== false && !options.isLoginRequest) {
    redirectToLogin(msg, { isLoginRequest: Boolean(options.isLoginRequest) })
  }
  throw new Error(msg || fallback || '请求失败')
}

export async function fetchWithToken(url, init = {}, options = {}) {
  const token = localStorage.getItem('token')
  const headers = new Headers(init.headers || {})
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  let response
  try {
    response = await fetch(url, { ...init, headers })
  } catch (error) {
    recordServiceFailure(error)
    throw error
  }
  return ensureResponseOk(response, options.fallback, options)
}

function cleanQueryString(params) {
  return new URLSearchParams(
    Object.entries(params || {}).filter(([, value]) => value !== undefined && value !== null && value !== '')
  ).toString()
}

function responseFilename(response, fallback) {
  const disposition = response.headers.get('content-disposition') || ''
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (encoded?.[1]) {
    try {
      return decodeURIComponent(encoded[1].replace(/^"|"$/g, ''))
    } catch {
      return encoded[1].replace(/^"|"$/g, '')
    }
  }
  const plain = disposition.match(/filename="?([^";]+)"?/i)
  return plain?.[1] || fallback
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  window.setTimeout(() => {
    URL.revokeObjectURL(url)
    link.remove()
  }, 0)
}

async function downloadCsvResponse(url, fallbackFilename, fallbackError, successMessage) {
  try {
    const response = await fetchWithToken(url, {}, { fallback: fallbackError })
    const blob = await response.blob()
    triggerDownload(blob, responseFilename(response, fallbackFilename))
    if (successMessage) ElMessage.success(successMessage)
    return true
  } catch (e) {
    showErrorMessage(e.message || fallbackError)
    return false
  }
}

// Auth
export const login = (data, config = {}) => api.post('/auth/login', data, config)
export const getMe = () => api.get('/auth/me')
export const updateProfile = data => api.put('/auth/profile', data)
export const register = data => api.post('/auth/register', data)
export const sendRegisterCode = (data, config = {}) => api.post('/auth/register/send-code', data, config)
export const getRegisterStatus = () => api.get('/auth/register-status')

// Playground persistence. These calls are progressive-enhancement: if the
// backend process has not been restarted with the new routes yet, the page
// should keep working as a temporary playground instead of showing global API
// failure toasts during generation.
const playgroundRequestOptions = config => ({ suppressErrorMessage: true, ...(config || {}) })
export const listPlaygroundSessions = (params = {}, config = {}) => api.get('/playground/sessions', { params, ...playgroundRequestOptions(config) })
export const getPlaygroundSessionSummary = (config = {}) => api.get('/playground/sessions/summary', playgroundRequestOptions(config))
export const createPlaygroundSession = (data, config = {}) => api.post('/playground/sessions', data, playgroundRequestOptions(config))
export const getPlaygroundSession = (id, config = {}) => api.get(`/playground/sessions/${id}`, playgroundRequestOptions(config))
export const updatePlaygroundSession = (id, data, config = {}) => api.patch(`/playground/sessions/${id}`, data, playgroundRequestOptions(config))
export const deletePlaygroundSession = (id, config = {}) => api.delete(`/playground/sessions/${id}`, playgroundRequestOptions(config))
export const createPlaygroundRun = (sessionId, data, config = {}) => api.post(`/playground/sessions/${sessionId}/runs`, data, playgroundRequestOptions(config))
export const updatePlaygroundRun = (runId, data, config = {}) => api.patch(`/playground/runs/${runId}`, data, playgroundRequestOptions(config))
export const deletePlaygroundRun = (runId, config = {}) => api.delete(`/playground/runs/${runId}`, playgroundRequestOptions(config))
export const createPlaygroundArtifact = (runId, data, config = {}) => api.post(`/playground/runs/${runId}/artifacts`, data, playgroundRequestOptions(config))
export const updatePlaygroundArtifact = (artifactId, data, config = {}) => api.patch(`/playground/artifacts/${artifactId}`, data, playgroundRequestOptions(config))
export const deletePlaygroundArtifact = (artifactId, config = {}) => api.delete(`/playground/artifacts/${artifactId}`, playgroundRequestOptions(config))
export const sendPasswordResetCode = (data, config = {}) => api.post('/auth/password-reset/send-code', data, config)
export const resetPassword = (data, config = {}) => api.post('/auth/password-reset', data, config)

const withParamsConfig = (params, config = {}) => ({ ...(config || {}), params })

// Channels
export const getChannels = (config = {}) => api.get('/admin/channels', config)
export const createChannel = data => api.post('/admin/channels', data)
export const updateChannel = (id, data) => api.put(`/admin/channels/${id}`, data)
export const deleteChannel = id => api.delete(`/admin/channels/${id}`)
export const testChannel = id => api.post(`/admin/channels/${id}/test`)
// 目录校验只维护已录入模型的可用性；浏览和导入上游目录是两个明确的管理员动作。
export const syncChannel = id => api.post(`/admin/channels/${id}/sync`)
export const syncAllChannels = () => api.post('/admin/channels/sync-all')
export const previewChannelModelCatalog = id => api.post(`/admin/channels/${id}/models/catalog-preview`)
export const importChannelModelsFromCatalog = (id, upstreamModels) => api.post(
  `/admin/channels/${id}/models/import-from-catalog`,
  { upstream_models: upstreamModels },
)
export const addChannelModels = (id, data) => api.post(`/admin/channels/${id}/models`, data)
export const updateChannelModel = (cid, mid, data) => api.put(`/admin/channels/${cid}/models/${mid}`, data)
export const updateChannelModelAvailability = (cid, mid, action) => api.post(`/admin/channels/${cid}/models/${mid}/availability`, { action })
export const deleteChannelModel = (cid, mid) => api.delete(`/admin/channels/${cid}/models/${mid}`)
export const getChannelModelsWithBindings = id => api.get(`/admin/channels/${id}/models-with-bindings`)
export const downloadChannelTemplate = () => {
  fetchWithToken('/api/admin/channels/template', {}, { fallback: '下载失败' })
    .then(r => r.blob())
    .then(blob => {
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = 'channel_template.csv'
      link.click()
    })
    .catch(e => { ElMessage.error(e.message || '下载模板失败') })
}
export const bulkImportChannels = (file) => {
  const form = new FormData()
  form.append('file', file)
  return api.post('/admin/channels/bulk-import', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

// Channel Batch Operations
export const batchChannelAction = (action, channel_ids) => api.post('/admin/channels/batch', { action, channel_ids })

// Channel Groups
export const getChannelGroups = () => api.get('/admin/channels/groups')
export const getChannelsByGroup = (group) => api.get('/admin/channels', { params: group ? { group } : {} })

// Channel Speed Test
export const speedTestAll = () => api.post('/admin/channels/speed-test', null, { timeout: 120000 })
export const speedTestChannel = (id) => api.post(`/admin/channels/${id}/speed-test`, null, { timeout: 60000 })

// Channel Balance
export const getChannelBalance = (id, config = {}) => api.get(`/admin/channels/${id}/balance`, config)
export const checkAllBalances = (config = {}) => api.post('/admin/channels/check-balances', null, { timeout: 60000, ...config })

// Channel Clone
export const cloneChannel = (id) => api.post(`/admin/channels/${id}/clone`)

// Model Aliases
export const getModelAliases = () => api.get('/admin/model-aliases')
export const createModelAlias = data => api.post('/admin/model-aliases', data)
export const updateModelAlias = (id, data) => api.put(`/admin/model-aliases/${id}`, data)
export const deleteModelAlias = id => api.delete(`/admin/model-aliases/${id}`)

// Organizations
export const getOrganizations = () => api.get('/admin/organizations')
export const createOrganization = (data, config = {}) => api.post('/admin/organizations', data, config)
export const updateOrganization = (id, data, config = {}) => api.put(`/admin/organizations/${id}`, data, config)
export const deleteOrganization = id => api.delete(`/admin/organizations/${id}`)
export const rechargeOrganization = (id, amount, remark) =>
  api.post(`/admin/organizations/${id}/recharge?amount=${amount}&remark=${remark || ''}`)

// Admin Payments
export const getAdminPayments = params => api.get('/admin/payments', { params })
export const getAdminPaymentDetail = paymentId => api.get(`/admin/payments/${paymentId}`)
export const refundAdminPayment = (paymentId, data) => api.post(`/admin/payments/${paymentId}/refund`, data)
export const manualAdjustBalance = data => api.post('/admin/payments/manual-adjust', data)
export const exportAdminPayments = params => {
  const qs = new URLSearchParams(
    Object.entries(params || {}).filter(([, value]) => value !== undefined && value !== null && value !== '')
  ).toString()
  const url = `/api/admin/payments/export${qs ? `?${qs}` : ''}`
  fetchWithToken(url, {}, { fallback: '导出支付订单失败' })
    .then(r => r.blob())
    .then(blob => {
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `payments_${new Date().toISOString().slice(0, 10)}.csv`
      link.click()
      URL.revokeObjectURL(link.href)
    })
    .catch(e => { ElMessage.error(e.message || '导出支付订单失败') })
}
export const getAccountLedger = params => api.get('/admin/account-ledger', { params })
export const exportAccountLedger = params => {
  const qs = new URLSearchParams(
    Object.entries(params || {}).filter(([, value]) => value !== undefined && value !== null && value !== '')
  ).toString()
  const url = `/api/admin/account-ledger/export${qs ? `?${qs}` : ''}`
  fetchWithToken(url, {}, { fallback: '导出失败' })
    .then(r => r.blob())
    .then(blob => {
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `account_ledger_${new Date().toISOString().slice(0,10)}.csv`
      link.click()
      URL.revokeObjectURL(link.href)
    })
    .catch(e => { ElMessage.error(e.message || '导出财务流水失败') })
}
export const getRechargeRecords = params => api.get('/admin/recharge-records', { params })
export const getRechargeRecordDetail = recordId => api.get(`/admin/recharge-records/${recordId}`)
export const exportRechargeRecords = params => {
  const qs = new URLSearchParams(
    Object.entries(params || {}).filter(([, value]) => value !== undefined && value !== null && value !== '')
  ).toString()
  const url = `/api/admin/recharge-records/export${qs ? `?${qs}` : ''}`
  fetchWithToken(url, {}, { fallback: '导出台账失败' })
    .then(r => r.blob())
    .then(blob => {
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `recharge_records_${new Date().toISOString().slice(0, 10)}.csv`
      link.click()
      URL.revokeObjectURL(link.href)
    })
    .catch(e => { ElMessage.error(e.message || '导出台账失败') })
}

// Distribution
export const resolveDistributionCode = refCode => api.get(`/admin/distribution/codes/${encodeURIComponent(refCode)}/resolve`, { suppressErrorMessage: true })
export const getDistributionRoles = () => api.get('/admin/distribution/roles')
export const getDistributionRoleAssignments = params => api.get('/admin/distribution/role-assignments', { params })
export const createDistributionRoleAssignment = data => api.post('/admin/distribution/role-assignments', data)
export const updateDistributionRoleAssignment = (id, data) => api.put(`/admin/distribution/role-assignments/${id}`, data)
export const deleteDistributionRoleAssignment = id => api.delete(`/admin/distribution/role-assignments/${id}`)
export const getDistributionSources = params => api.get('/admin/distribution/sources', { params })
export const createDistributionSource = data => api.post('/admin/distribution/sources', data)
export const updateDistributionSource = (id, data) => api.put(`/admin/distribution/sources/${id}`, data)
export const deleteDistributionSource = id => api.delete(`/admin/distribution/sources/${id}`, { suppressErrorMessage: true })
export const enableDistributionSource = id => api.post(`/admin/distribution/sources/${id}/enable`)
export const disableDistributionSource = id => api.post(`/admin/distribution/sources/${id}/disable`)
export const createDistributionCode = id => api.post(`/admin/distribution/sources/${id}/codes`)
export const disableDistributionCode = id => api.post(`/admin/distribution/codes/${id}/disable`)
export const getDistributionAttributions = params => api.get('/admin/distribution/attributions', { params })
export const bindDistributionAttribution = data => api.post('/admin/distribution/attributions/bind', data)
export const rebindDistributionAttribution = data => api.post('/admin/distribution/attributions/rebind', data)
export const deleteDistributionAttribution = userId => api.delete(`/admin/distribution/attributions/${userId}`, { suppressErrorMessage: true })
export const getDistributionAttributionHistory = userId => api.get(`/admin/distribution/attributions/${userId}/history`)
export const getSalesPerformanceReport = params => api.get('/admin/distribution/reports/sales-performance', { params })
export const getPartnerRevenueReport = params => api.get('/admin/distribution/reports/partner-revenue', { params })
export const exportSalesPerformanceReport = params => {
  const qs = cleanQueryString(params)
  const url = `/api/admin/distribution/reports/sales-performance/export${qs ? `?${qs}` : ''}`
  return downloadCsvResponse(url, `sales_performance_${new Date().toISOString().slice(0, 10)}.csv`, '导出销售绩效失败', '销售绩效 CSV 已开始下载')
}
export const exportPartnerRevenueReport = params => {
  const qs = cleanQueryString(params)
  const url = `/api/admin/distribution/reports/partner-revenue/export${qs ? `?${qs}` : ''}`
  return downloadCsvResponse(url, `partner_revenue_${new Date().toISOString().slice(0, 10)}.csv`, '导出渠道分成失败', '渠道分成 CSV 已开始下载')
}
export const getDistributionSettlements = params => api.get('/admin/distribution/settlements', { params })
export const generateDistributionSettlement = data => api.post('/admin/distribution/settlements/generate', data)
export const getDistributionSettlementDetail = id => api.get(`/admin/distribution/settlements/${id}`)
export const confirmDistributionSettlement = id => api.post(`/admin/distribution/settlements/${id}/confirm`)
export const deferDistributionSettlement = id => api.post(`/admin/distribution/settlements/${id}/defer`)
export const markDistributionSettlementPaid = (id, data) => api.post(`/admin/distribution/settlements/${id}/mark-paid`, data)
export const voidDistributionSettlement = id => api.post(`/admin/distribution/settlements/${id}/void`)
export const deleteDistributionSettlement = id => api.delete(`/admin/distribution/settlements/${id}`)
export const uploadDistributionSettlementAttachment = (id, { file, attachment_type, remark }) => {
  const form = new FormData()
  form.append('file', file)
  form.append('attachment_type', attachment_type)
  if (remark) form.append('remark', remark)
  return api.post(`/admin/distribution/settlements/${id}/attachments`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}
export const deleteDistributionSettlementAttachment = (settlementId, attachmentId) => api.delete(`/admin/distribution/settlements/${settlementId}/attachments/${attachmentId}`)
export const downloadDistributionSettlementAttachment = async (settlementId, attachment) => {
  const response = await fetchWithToken(`/api/admin/distribution/settlements/${settlementId}/attachments/${attachment.id}`, {}, { fallback: '下载附件失败' })
  const blob = await response.blob()
  triggerDownload(blob, responseFilename(response, attachment.file_name || 'settlement-attachment'))
  return true
}
export const exportDistributionSettlement = id => {
  return downloadCsvResponse(
    `/api/admin/distribution/settlements/${id}/export`,
    `distribution_settlement_${new Date().toISOString().slice(0, 10)}.csv`,
    '导出渠道结算单失败',
    '渠道结算单 CSV 已开始下载'
  )
}

// User invitations
export const resolveInviteCode = inviteCode => api.get(`/invitations/codes/${encodeURIComponent(inviteCode)}/resolve`, { suppressErrorMessage: true })
export const getMyInvitation = () => api.get('/invitations/me')
export const getMyInviteRelations = params => api.get('/invitations/me/relations', { params })
export const getMyInviteRewards = params => api.get('/invitations/me/rewards', { params })
export const getInvitationOverview = () => api.get('/admin/invitations/overview')
export const getInviteCodes = params => api.get('/admin/invitations/codes', { params })
export const getInviteRelations = params => api.get('/admin/invitations/relations', { params })
export const getInviteRewards = params => api.get('/admin/invitations/rewards', { params })
export const enableInviteCode = id => api.post(`/admin/invitations/codes/${id}/enable`)
export const disableInviteCode = id => api.post(`/admin/invitations/codes/${id}/disable`)
export const revokeInviteReward = (id, data) => api.post(`/admin/invitations/rewards/${id}/revoke`, data, { suppressErrorMessage: true })

// Users
export const getUsers = (orgId) => api.get('/admin/users', { params: { org_id: orgId } })
export const createUser = data => api.post('/admin/users', data)
export const updateUser = (id, data) => api.put(`/admin/users/${id}`, data)
export const toggleUser = id => api.put(`/admin/users/${id}/toggle`)
export const deleteUser = id => api.delete(`/admin/users/${id}`)

// API Keys
export const getKeys = () => api.get('/admin/users/keys')
export const createKey = data => api.post('/admin/users/keys', data)
export const deleteKey = id => api.delete(`/admin/users/keys/${id}`)
export const renameKey = (id, name) => api.put(`/admin/users/keys/${id}/name`, { name })
export const updateKeySettings = (id, data) => api.put(`/admin/users/keys/${id}/settings`, data)
export const updateKeyChargeMode = (id, charge_mode) => api.put(`/admin/users/keys/${id}/charge-mode`, { charge_mode })
export const syncOrgKeys = (orgId) => api.post('/admin/users/keys/sync-org', null, { params: orgId ? { org_id: orgId } : {} })
export const getKeyStats = (keyId) => api.get(`/admin/users/keys/${keyId}/stats`)
export const batchKeyAction = (action, key_ids) => api.post('/admin/users/keys/batch', { action, key_ids })
export const createKeyForUser = (userId, data) => api.post(`/admin/users/${userId}/keys`, data)

// Billing
export const getUsageList = (params, config = {}) => api.get('/admin/billing/usage', withParamsConfig(params, config))
export const getUsageSummary = (params, config = {}) => api.get('/admin/billing/summary', withParamsConfig(params, config))
export const getUsageByModel = (params, config = {}) => api.get('/admin/billing/summary/by-model', withParamsConfig(params, config))
export const getUsageByChannel = (params, config = {}) => api.get('/admin/billing/summary/by-channel', withParamsConfig(params, config))
export const getUsageTrend = (params, config = {}) => api.get('/admin/billing/trend', withParamsConfig(params, config))
export const getUsageByOrg = (params, config = {}) => api.get('/admin/billing/summary/by-org', withParamsConfig(params, config))
export const getModelPolicy = (params, config = {}) => api.get('/admin/model-policy', withParamsConfig(params, config))
export const updateModelPolicy = (data, params, config = {}) => api.put('/admin/model-policy', data, withParamsConfig(params, config))
export const updateMemberModelExtra = (userId, data, params, config = {}) => api.put(`/admin/model-policy/member/${userId}`, data, withParamsConfig(params, config))
export const getUsageByUser = (params, config = {}) => api.get('/admin/billing/summary/by-user', withParamsConfig(params, config))
export const getMyStats = (params, config = {}) => api.get('/admin/billing/my-stats', withParamsConfig(params, config))
export const getChannelCostSummary = (params, config = {}) => api.get('/admin/billing/channel-costs/summary', withParamsConfig(params, config))
export const exportUsage = params => {
  const qs = new URLSearchParams(params).toString()
  const url = `/api/admin/billing/export?${qs}`
  fetchWithToken(url, {}, { fallback: '导出失败' })
    .then(r => r.blob())
    .then(blob => {
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `usage_${new Date().toISOString().slice(0,10)}.csv`
      link.click()
    })
    .catch(e => { ElMessage.error(e.message || '导出用量失败') })
}

// Available Models (JWT auth, for Playground & Docs)
export const getAvailableModels = () => api.get('/admin/channels/models/available', { timeout: MODEL_LIST_TIMEOUT })

// Public model directory: use the selected API Key instead of the web-session
// permission, so the API document only shows models that this key can call.
export const getApiKeyModels = async (apiKey) => {
  const response = await fetchWithToken(
    withDeploymentPrefix('/v1/models'),
    { headers: { Authorization: `Bearer ${apiKey}` } },
    { fallback: '读取 API 模型目录失败', redirectOnUnauthorized: false },
  )
  const payload = await response.json()
  return Array.isArray(payload?.data) ? payload.data : []
}

// Model Marketplace
export const getModelMarketplace = () => api.get('/admin/channels/models/marketplace', { timeout: MODEL_LIST_TIMEOUT })

// System Settings & Audit
export const getSettings = (config = {}) => api.get('/admin/settings', config)
export const updateSettings = data => api.put('/admin/settings', data)
export const getAuditLogs = params => api.get('/admin/audit-logs', { params })
export const getAdminTasks = params => api.get('/admin/tasks', { params })
export const getAdminTask = taskId => api.get(`/admin/tasks/${taskId}`)
export const cancelAdminTask = taskId => api.post(`/admin/tasks/${taskId}/cancel`)
export const deleteAdminTask = taskId => api.delete(`/admin/tasks/${taskId}`)
export const downloadBrowserLocalTaskVideo = taskId => api.get(`/admin/tasks/${taskId}/browser-local-video`, {
  responseType: 'blob',
  timeout: 300000,
  suppressErrorMessage: true,
})
export const getMyTasks = params => {
  const token = localStorage.getItem('apiKey') || localStorage.getItem('token')
  return axios.get(withDeploymentPrefix('/v1/tasks'), {
    baseURL: '',
    headers: { Authorization: `Bearer ${token}` },
    params,
  }).then(r => r.data)
}
export const cancelMyTask = taskId => {
  const token = localStorage.getItem('apiKey') || localStorage.getItem('token')
  return axios.post(withDeploymentPrefix(`/v1/tasks/${taskId}/cancel`), null, {
    baseURL: '',
    headers: { Authorization: `Bearer ${token}` },
  }).then(r => r.data)
}

// Alert Center
export const getAlertsStatus = (config = {}) => api.get('/admin/alerts/status', config)
export const testWebhook = () => api.post('/admin/alerts/test-webhook')
export const resetChannelStatus = id => api.post(`/admin/channels/${id}/reset-status`)

// Profit Analysis
export const getProfitAnalysis = (params, config = {}) => api.get('/admin/billing/profit', withParamsConfig(params, config))
export const getReconciliationAnalysis = (params, config = {}) => api.get('/admin/billing/reconciliation', withParamsConfig(params, config))
export const updateReconciliationIssueStatus = (issueId, status, handling_note) => api.put(`/admin/billing/reconciliation/issues/${issueId}/status`, { status, handling_note })

// Model Pricing
export const getModelPricing = () => api.get('/admin/billing/model-pricing')
export const updateModelPricing = (id, data) => api.put(`/admin/billing/model-pricing/${id}`, data)

// Published Models (模型管理)
export const getPublishedModels = (publishedOnly) => api.get('/admin/published-models', {
  params: { published_only: publishedOnly || false },
  timeout: MODEL_LIST_TIMEOUT,
})
export const exportPublishedModels = () => {
  const columns = [
    ['model_name', '模型名'],
    ['category_label', '类型'],
    ['is_hot_text', '火热标签'],
    ['pricing_mode_label', '计费模式'],
    ['market_price', '原厂公开参考价'],
    ['channel_cost', '实际渠道结算成本'],
    ['platform_price', '当前售价'],
    ['distribution_commission_cap_rate_text', '渠道分成比例'],
    ['limited_sale_status', '限时售价状态'],
    ['limited_sale_ends_at_text', '限时结束时间'],
    ['markup_ratio', '倍率'],
    ['tested_at_text', '检测时间'],
  ]
  const categoryLabels = {
    chat: '对话',
    embedding: '向量',
    image: '图像',
    video: '视频',
    audio: '音频',
    rerank: '重排序',
    tts: '语音合成',
    transcribe: '语音转写',
    transcription: '语音转写',
  }
  const pricingModeLabels = {
    token: '按 Token',
    request: '按次',
    second: '按秒',
    tiered_second: '阶梯秒价',
  }
  const formatPrice = (row, type) => {
    const mode = row.pricing_mode || 'token'
    if (mode === 'request') {
      const value = type === 'market'
        ? (row.cap_per_request || row.price_cap_request || 0)
        : type === 'cost'
          ? (row.cost_per_request || row.price_per_request || 0)
          : (row.effective_sale_per_request ?? row.charge_per_request ?? row.sale_per_request ?? row.price_per_request ?? 0)
      return `¥${value}/次`
    }
    if (mode === 'second' || mode === 'tiered_second') {
      const value = type === 'market'
        ? (row.cap_per_second || 0)
        : type === 'cost'
          ? (row.cost_per_second || 0)
          : (row.effective_sale_per_second ?? row.charge_per_second ?? row.sale_per_second ?? 0)
      return mode === 'tiered_second' && value <= 0 ? '阶梯计价' : `¥${value}/秒`
    }
    const input = type === 'market'
      ? (row.cap_input || row.price_cap_input || 0)
      : type === 'cost'
        ? (row.cost_input || row.input_price || 0)
        : (row.effective_sale_input ?? row.charge_input ?? row.sale_input ?? row.input_price ?? 0)
    const output = type === 'market'
      ? (row.cap_output || row.price_cap_output || 0)
      : type === 'cost'
        ? (row.cost_output || row.output_price || 0)
        : (row.effective_sale_output ?? row.charge_output ?? row.sale_output ?? row.output_price ?? 0)
    return `输入 ¥${input}/1M · 输出 ¥${output}/1M`
  }
  const formatDateTime = (value) => {
    return formatServerDateTime(value) || String(value || '')
  }
  const escapeCsv = (value) => {
    if (Array.isArray(value)) value = value.join(', ')
    if (typeof value === 'boolean') value = value ? '是' : '否'
    if (value === null || value === undefined) value = ''
    const text = String(value)
    if (/[",\n]/.test(text)) return `"${text.replace(/"/g, '""')}"`
    return text
  }
  return api.get('/admin/published-models', {
    params: { published_only: true },
    timeout: MODEL_LIST_TIMEOUT,
  })
    .then(rows => {
      const normalizedRows = rows.map(row => ({
        model_name: row.display_name || row.model_id,
        category_label: categoryLabels[row.category] || row.category || '',
        is_hot_text: row.is_hot ? '是' : '否',
        pricing_mode_label: pricingModeLabels[row.pricing_mode] || row.pricing_mode || '',
        market_price: formatPrice(row, 'market'),
        channel_cost: formatPrice(row, 'cost'),
        platform_price: formatPrice(row, 'sale'),
        distribution_commission_cap_rate_text: `${(Number(row.distribution_commission_cap_rate || 0) * 100).toFixed(2)}%`,
        limited_sale_status: row.limited_sale_active ? '生效中' : row.limited_sale_enabled ? '未生效' : '',
        limited_sale_ends_at_text: row.limited_sale_enabled ? formatDateTime(row.limited_sale_ends_at) : '',
        markup_ratio: row.markup_ratio ?? row.markup_rate ?? '',
        tested_at_text: formatDateTime(row.tested_at),
      }))
      const lines = [
        columns.map(([, label]) => escapeCsv(label)).join(','),
        ...normalizedRows.map(row => columns.map(([key]) => escapeCsv(row[key])).join(',')),
      ]
      const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `published_models_${new Date().toISOString().slice(0, 10)}.csv`
      link.click()
      URL.revokeObjectURL(link.href)
    })
    .catch(e => { ElMessage.error(e.message || '导出已发布模型失败') })
}
export const createPublishedModel = data => api.post('/admin/published-models', data, { timeout: MODEL_OP_TIMEOUT })
export const updatePublishedModel = (modelId, data) => api.put(`/admin/published-models/${encodeURIComponent(modelId)}`, data, { timeout: MODEL_OP_TIMEOUT })
export const deletePublishedModel = modelId => api.delete(`/admin/published-models/${encodeURIComponent(modelId)}`, { timeout: MODEL_OP_TIMEOUT })
export const togglePublishedModel = modelId => api.post(`/admin/published-models/${encodeURIComponent(modelId)}/toggle`, null, { timeout: MODEL_OP_TIMEOUT })
export const getModelProviders = modelId => api.get(`/admin/published-models/${encodeURIComponent(modelId)}/providers`, { timeout: MODEL_LIST_TIMEOUT })
export const addModelProvider = (modelId, data) => api.post(`/admin/published-models/${encodeURIComponent(modelId)}/providers`, data)
export const removeModelProvider = (modelId, providerId) => api.delete(`/admin/published-models/${encodeURIComponent(modelId)}/providers/${providerId}`)
export const updateProviderOrder = (modelId, data) => api.put(`/admin/published-models/${encodeURIComponent(modelId)}/providers/order`, data)
export const testModelProviders = modelId => api.post(`/admin/published-models/${encodeURIComponent(modelId)}/test`, null, { timeout: MODEL_OP_TIMEOUT })
export const recheckAllModels = ({ safeMedia = true } = {}) => api.post('/admin/published-models/recheck', null, {
  params: { safe_media: safeMedia },
  timeout: BULK_MODEL_OP_TIMEOUT,
})
export const getPendingPool = () => api.get('/admin/published-models/pending-pool', { timeout: MODEL_LIST_TIMEOUT })
export const batchPublishModels = data => api.post('/admin/published-models/batch-publish', data)
export const publishOneModel = data => api.post('/admin/published-models/publish-one', data, { timeout: 180000 })
export const smartDiscover = () => api.get('/admin/published-models/smart-discover')
export const smartPublish = data => api.post('/admin/published-models/smart-publish', data, { timeout: 180000 })
export const smartTest = data => api.post('/admin/published-models/smart-test', data, { timeout: 180000 })
export const uploadPublishedModelExampleAsset = (modelId, file) => {
  const form = new FormData()
  form.append('file', file)
  return api.post(`/admin/published-models/${encodeURIComponent(modelId)}/example-assets/upload`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: MODEL_OP_TIMEOUT,
  })
}
export const deletePublishedModelExampleAsset = (modelId, assetUrl) => api.delete(
  `/admin/published-models/${encodeURIComponent(modelId)}/example-assets`,
  {
    params: { asset_url: assetUrl },
    timeout: MODEL_OP_TIMEOUT,
  },
)

// Payment
export const createPayment = data => api.post('/payment/create', data)
export const getPaymentStatus = orderNo => api.get(`/payment/status/${orderNo}`)
export const getPaymentHistory = () => api.get('/payment/history')

// Security Logs & Notifications & Error Analysis
export const getSecurityLogs = params => api.get('/auth/security-logs', { params })
export const getErrorAnalysis = params => api.get('/admin/billing/error-analysis', { params })
export const getNotifications = (config = {}) => api.get('/auth/notifications', config)
export const getFeedbackList = params => api.get('/feedback', { params })
export const getFeedbackDetail = id => api.get(`/feedback/${id}`)
export const getFeedbackTargets = () => api.get('/feedback/targets')
export const createFeedback = data => api.post('/feedback', data)
export const replyFeedback = (id, data) => api.post(`/feedback/${id}/reply`, data)
export const closeFeedback = id => api.post(`/feedback/${id}/close`)
export const getSystemNoticeList = params => api.get('/system-notices', { params })
export const getSystemNoticeSummary = () => api.get('/system-notices/summary')
export const createSystemNotice = data => api.post('/system-notices', data)
export const markSystemNoticeRead = id => api.post(`/system-notices/${id}/read`)

// Usage Advanced (logging & monitoring)
export const getUsageCount = params => api.get('/admin/billing/usage/count', { params })
export const getUsageModels = () => api.get('/admin/billing/usage/models')
export const getUsageDetail = id => api.get(`/admin/billing/usage/${id}/detail`)
export const getUsageByRequestId = (requestId, options = {}) => api.get(
  `/admin/billing/usage/by-request/${encodeURIComponent(requestId)}`,
  options,
)

// Alert Rules
export const getAlertRules = (config = {}) => api.get('/admin/billing/alert-rules', config)
export const createAlertRule = data => api.post('/admin/billing/alert-rules', data)
export const createRecommendedAlertRules = () => api.post('/admin/billing/alert-rules/recommended')
export const updateAlertRule = (id, data) => api.put(`/admin/billing/alert-rules/${id}`, data)
export const deleteAlertRule = id => api.delete(`/admin/billing/alert-rules/${id}`)
export const evaluateAlertRules = () => api.post('/admin/billing/alert-rules/evaluate')

// ── 新增功能 API ──────────────────────────────────────────────

// Subscription Plans (admin)
export const getSubscriptionPlans = () => api.get('/admin/subscriptions/plans')
export const createSubscriptionPlan = data => api.post('/admin/subscriptions/plans', data)
export const updateSubscriptionPlan = (id, data) => api.put(`/admin/subscriptions/plans/${id}`, data)
export const deleteSubscriptionPlan = id => api.delete(`/admin/subscriptions/plans/${id}`)
export const getSubscriptionList = params => api.get('/admin/subscriptions/list', { params })
export const grantSubscription = (userId, planId) => api.post(`/admin/subscriptions/grant?user_id=${userId}&plan_id=${planId}`)

// Subscription (user)
export const getMySubscription = () => api.get('/admin/subscriptions/my')
export const getAvailablePlans = () => api.get('/admin/subscriptions/plans/available')
export const subscribePlan = data => api.post('/admin/subscriptions/subscribe', data)

// Midjourney
export const mjImagine = data => {
  const token = localStorage.getItem('apiKey') || localStorage.getItem('token')
  return axios.post(withDeploymentPrefix('/v1/mj/imagine'), data, {
    baseURL: '',
    headers: { Authorization: `Bearer ${token}` },
    timeout: 60000,
  }).then(r => r.data)
}
export const mjAction = data => {
  const token = localStorage.getItem('apiKey') || localStorage.getItem('token')
  return axios.post(withDeploymentPrefix('/v1/mj/action'), data, {
    baseURL: '',
    headers: { Authorization: `Bearer ${token}` },
  }).then(r => r.data)
}
export const getMjTasks = (params) => {
  const token = localStorage.getItem('apiKey') || localStorage.getItem('token')
  return axios.get(withDeploymentPrefix('/v1/tasks'), {
    baseURL: '',
    headers: { Authorization: `Bearer ${token}` },
    params: { task_type: 'midjourney', limit: 30, ...params },
  }).then(r => r.data)
}
