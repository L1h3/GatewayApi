const INTERNAL_PREFIXES = ['/api/', '/v1/', '/v1beta/', '/videos/']

function normalizePrefix(value = '') {
  const prefix = String(value || '').trim().replace(/\/+$/, '')
  if (!prefix || prefix === '/') return ''
  return prefix.startsWith('/') ? prefix : `/${prefix}`
}

export function deploymentPrefix(locationLike = globalThis.location) {
  const pathname = String(locationLike?.pathname || '')
  if (pathname === '/force' || pathname.startsWith('/force/')) return '/force'
  return normalizePrefix(import.meta.env?.VITE_PUBLIC_PATH || import.meta.env?.BASE_URL || '')
}

export function withDeploymentPrefix(path = '', locationLike = globalThis.location) {
  const value = String(path || '')
  if (!value || /^[a-z][a-z0-9+.-]*:/i.test(value) || !value.startsWith('/')) return value
  const prefix = deploymentPrefix(locationLike)
  if (!prefix || value === prefix || value.startsWith(`${prefix}/`)) return value
  if (!INTERNAL_PREFIXES.some(item => value.startsWith(item))) return value
  return `${prefix}${value}`
}

export function resolveDeploymentUrl(url = '', locationLike = globalThis.location) {
  const value = String(url || '')
  if (!value || /^[a-z][a-z0-9+.-]*:/i.test(value)) return value
  if (!value.startsWith('/')) return value
  const origin = String(locationLike?.origin || '')
  return `${origin}${withDeploymentPrefix(value, locationLike)}`
}
