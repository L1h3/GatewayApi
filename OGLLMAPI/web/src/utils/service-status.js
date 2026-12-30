import { reactive } from 'vue'

export const serviceStatusState = reactive({
  active: false,
  kind: '',
  title: '',
  message: '',
  detail: '',
  statusCode: null,
  failures: 0,
  since: null,
})

function getResponseStatus(error) {
  return error?.response?.status ?? error?.status ?? null
}

function getResponseMessage(error) {
  const data = error?.response?.data ?? error?.data
  return data?.error?.message
    || data?.detail
    || error?.message
    || ''
}

function getResponseCode(error) {
  const data = error?.response?.data ?? error?.data
  return data?.error?.code || data?.code || ''
}

function getHeaderValue(headers, name) {
  if (!headers) return ''
  if (typeof headers.get === 'function') {
    return headers.get(name) || headers.get(name.toLowerCase()) || ''
  }
  return headers[name] || headers[name.toLowerCase()] || ''
}

function isNetworkFailure(error) {
  const message = String(error?.message || '')
  return !error?.response && /network|failed to fetch|load failed/i.test(message)
}

function isMaintenanceFailure(error, status) {
  if (status !== 503) return false
  const serviceStatus = String(getHeaderValue(error?.response?.headers ?? error?.headers, 'X-Service-Status') || '').toLowerCase()
  const code = String(getResponseCode(error) || '').toUpperCase()
  return serviceStatus === 'maintenance' || code === 'MAINTENANCE_MODE'
}

function activateServiceStatus({ kind, title, message, detail, statusCode, failures }) {
  serviceStatusState.active = true
  serviceStatusState.kind = kind || 'server'
  serviceStatusState.title = title
  serviceStatusState.message = message
  serviceStatusState.detail = detail || ''
  serviceStatusState.statusCode = statusCode || null
  serviceStatusState.failures = failures || 1
  serviceStatusState.since = serviceStatusState.since || new Date().toISOString()
}

export function clearServiceStatus() {
  serviceStatusState.active = false
  serviceStatusState.kind = ''
  serviceStatusState.title = ''
  serviceStatusState.message = ''
  serviceStatusState.detail = ''
  serviceStatusState.statusCode = null
  serviceStatusState.failures = 0
  serviceStatusState.since = null
}

export function recordServiceSuccess() {
  if (serviceStatusState.active && serviceStatusState.kind !== 'maintenance') {
    clearServiceStatus()
  }
}

export function recordServiceFailure(error) {
  const status = getResponseStatus(error)
  const message = getResponseMessage(error)

  if (isMaintenanceFailure(error, status)) {
    activateServiceStatus({
      kind: 'maintenance',
      title: '服务器正在抢修',
      message: '系统已进入维护或临时不可用状态，技术团队正在处理，请稍后再试。',
      detail: message,
      statusCode: status,
      failures: 1,
    })
    return true
  }

  if (isNetworkFailure(error)) {
    return false
  }

  if (!(status >= 500 && status <= 599)) {
    return false
  }

  // 普通 5xx 只代表某个请求失败，不能直接升级成全站抢修页。
  return false
}
