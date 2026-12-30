export const LANGUAGE_STORAGE_KEY = 'lang'
export const DEFAULT_LANGUAGE = 'zh'

function readStoredLanguage(storage = globalThis.localStorage) {
  try {
    return storage?.getItem?.(LANGUAGE_STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

function collectNavigatorLanguages(navigatorLike = globalThis.navigator) {
  const values = [
    ...(Array.isArray(navigatorLike?.languages) ? navigatorLike.languages : []),
    navigatorLike?.language,
    navigatorLike?.userLanguage,
  ]
  return values
    .map(value => String(value || '').trim())
    .filter(Boolean)
}

export function normalizeLanguage(lang) {
  const value = String(lang || '').toLowerCase()
  if (value.startsWith('en')) return 'en'
  if (value.startsWith('zh')) return 'zh'
  return DEFAULT_LANGUAGE
}

export function detectPreferredLanguage(navigatorLike = globalThis.navigator) {
  const [primary] = collectNavigatorLanguages(navigatorLike)
  if (!primary) return DEFAULT_LANGUAGE
  return primary.toLowerCase().startsWith('zh') ? 'zh' : 'en'
}

export function resolveInitialLanguage(options = {}) {
  const saved = readStoredLanguage(options.storage)
  return saved ? normalizeLanguage(saved) : detectPreferredLanguage(options.navigator)
}

export function getActiveLanguage(options = {}) {
  const saved = readStoredLanguage(options.storage)
  if (saved) return normalizeLanguage(saved)

  const htmlLang = options.document?.documentElement?.getAttribute?.('lang')
    || globalThis.document?.documentElement?.getAttribute?.('lang')
  if (htmlLang) return normalizeLanguage(htmlLang)

  return detectPreferredLanguage(options.navigator)
}

export function saveLanguagePreference(lang, storage = globalThis.localStorage) {
  const normalized = normalizeLanguage(lang)
  try {
    storage?.setItem?.(LANGUAGE_STORAGE_KEY, normalized)
  } catch {
    // Ignore storage failures; the in-memory i18n locale still updates.
  }
  return normalized
}

export function languageToHtmlLang(lang) {
  return normalizeLanguage(lang) === 'zh' ? 'zh-CN' : 'en'
}

export function getAcceptLanguageHeader(lang = getActiveLanguage()) {
  return normalizeLanguage(lang) === 'en'
    ? 'en-US,en;q=0.9'
    : 'zh-CN,zh;q=0.9'
}
