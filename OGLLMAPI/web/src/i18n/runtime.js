import { nextTick, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { sourceEn, sourceEnPatterns, sourceEnSubstringBlocklist } from './source-en.js'
import { getActiveLanguage } from '../utils/language.js'

const HAN_RE = /[\u3400-\u9fff]/
const TRANSLATABLE_ATTRS = ['placeholder', 'title', 'aria-label', 'alt', 'empty-text']
const TEXT_SKIP_SELECTOR = 'script, style, textarea, input, [data-i18n-skip]'
const ATTR_SKIP_SELECTOR = 'script, style, [data-i18n-skip]'

const textNodeSources = new WeakMap()
const attrSources = new WeakMap()
const rootStates = new Map()
let elementFeedbackPatched = false

function currentLanguage() {
  return getActiveLanguage()
}

function shouldUseEnglish(lang = currentLanguage()) {
  return String(lang || '').toLowerCase().startsWith('en')
}

function hasHan(value) {
  return HAN_RE.test(String(value || ''))
}

function getTrimParts(value) {
  const raw = String(value ?? '')
  const leading = raw.match(/^\s*/)?.[0] || ''
  const trailing = raw.match(/\s*$/)?.[0] || ''
  return {
    leading,
    trailing,
    inner: raw.slice(leading.length, raw.length - trailing.length),
  }
}

function normalizeEnglishPunctuation(value) {
  return String(value)
    .replace(/「([^」]*)」/g, '"$1"')
    .replace(/“([^”]*)”/g, '"$1"')
    .replace(/（/g, ' (')
    .replace(/）/g, ')')
    .replace(/，/g, ', ')
    .replace(/。/g, '.')
    .replace(/；/g, '; ')
    .replace(/：/g, ': ')
    .replace(/、/g, ', ')
    .replace(/？/g, '?')
    .replace(/！/g, '!')
    .replace(/\s+([,.!?;:])/g, '$1')
}

function tidyEnglishSpacing(value) {
  return String(value)
    .replace(/\b(Add|Edit|Delete|Create|Manual|Estimated|Today|Default|Auto|Sync|Price|Channel|Model|Balance|Status|Enable|Enabled|Actions|Account|Recharge|Payment|Usage|API|System|Task|Feedback|Alert)(?=(Channel|Model|Cost|Name|Status|Source|Records|Ledger|Docs|Center|Market|Guardrails|Management|Key|Balance|Log|Logs|Analysis|Settings)\b)/g, '$1 ')
    .replace(/\b(days?|Day|Week|Month|Quarter|Year)(?=(Usage|Cost|Spend|Consumption)\b)/g, '$1 ')
    .replace(/\b(Upstream|Published|Organization|Personal|Request|Response|Token|Input|Output)(?=(Model|Balance|Cost|Price|Limit|Quota|Body|Headers?|Tokens?)\b)/g, '$1 ')
}

function interpolate(value, params) {
  if (!params || typeof params !== 'object') return value
  return String(value).replace(/\{(\w+)\}/g, (_, key) => {
    return Object.prototype.hasOwnProperty.call(params, key) ? params[key] : `{${key}}`
  })
}

const sortedSourceEntries = Object.entries(sourceEn)
  .filter(([source]) => source.length > 1 && !sourceEnSubstringBlocklist.has(source))
  .sort((a, b) => b[0].length - a[0].length)

export function translateText(value, params, lang = currentLanguage()) {
  if (value === null || value === undefined) return value
  if (!shouldUseEnglish(lang)) return interpolate(value, params)

  const raw = String(value)
  if (!hasHan(raw)) return interpolate(raw, params)

  const { leading, inner, trailing } = getTrimParts(raw)
  if (!inner) return raw

  const exact = sourceEn[inner]
  if (exact) return `${leading}${interpolate(exact, params)}${trailing}`

  for (const [pattern, translate] of sourceEnPatterns) {
    const match = inner.match(pattern)
    if (match) {
      return `${leading}${interpolate(translate(...match), params)}${trailing}`
    }
  }

  let translated = inner
  for (const [source, target] of sortedSourceEntries) {
    if (translated.includes(source)) {
      translated = translated.split(source).join(target)
    }
  }

  translated = translated
    .replace(/(\d+(?:\.\d+)?)\s*天/g, '$1 days')
    .replace(/(\d+(?:\.\d+)?)\s*小时/g, '$1 hours')
    .replace(/(\d+(?:\.\d+)?)\s*分钟/g, '$1 minutes')
    .replace(/(\d+(?:\.\d+)?)\s*秒/g, '$1 seconds')
    .replace(/(\d+(?:\.\d+)?)\s*次/g, '$1 times')
    .replace(/(\d+(?:\.\d+)?)\s*条/g, '$1 records')
    .replace(/(\d+(?:\.\d+)?)\s*笔/g, '$1 entries')
    .replace(/(\d+(?:\.\d+)?)\s*个/g, '$1 items')

  const result = tidyEnglishSpacing(normalizeEnglishPunctuation(translated))
  if (hasHan(result)) {
    if (import.meta.env?.DEV && result !== inner) {
      console.warn('[i18n] Incomplete English translation, keeping source text:', { source: inner, result })
    }
    return `${leading}${interpolate(inner, params)}${trailing}`
  }
  return `${leading}${interpolate(result, params)}${trailing}`
}

export const tt = translateText

function localizeOptionPayload(payload) {
  if (typeof payload === 'string') return tt(payload)
  if (!payload || typeof payload !== 'object') return payload

  const next = { ...payload }
  for (const key of ['message', 'title', 'confirmButtonText', 'cancelButtonText', 'inputPlaceholder']) {
    if (typeof next[key] === 'string') next[key] = tt(next[key])
  }
  return next
}

export function patchElementPlusFeedback() {
  if (elementFeedbackPatched) return
  elementFeedbackPatched = true

  for (const method of ['success', 'warning', 'error', 'info', 'closeAll']) {
    if (typeof ElMessage[method] !== 'function' || method === 'closeAll') continue
    const original = ElMessage[method].bind(ElMessage)
    ElMessage[method] = (payload, ...args) => original(localizeOptionPayload(payload), ...args)
  }

  for (const method of ['alert', 'confirm', 'prompt']) {
    if (typeof ElMessageBox[method] !== 'function') continue
    const original = ElMessageBox[method].bind(ElMessageBox)
    ElMessageBox[method] = (message, title, options, ...args) => {
      if (title && typeof title === 'object' && options === undefined) {
        return original(tt(message), title, ...args)
      }
      return original(
        tt(message),
        typeof title === 'string' ? tt(title) : title,
        localizeOptionPayload(options),
        ...args
      )
    }
  }
}

function attrSourceFor(el) {
  let sources = attrSources.get(el)
  if (!sources) {
    sources = {}
    attrSources.set(el, sources)
  }
  return sources
}

function closestSkipsTextTranslation(node) {
  const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement
  return Boolean(el?.closest?.(TEXT_SKIP_SELECTOR))
}

function closestSkipsAttrTranslation(node) {
  const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement
  return Boolean(el?.closest?.(ATTR_SKIP_SELECTOR))
}

function translateTextNode(node, lang) {
  if (closestSkipsTextTranslation(node)) return
  const current = node.nodeValue || ''

  if (!shouldUseEnglish(lang)) {
    const source = textNodeSources.get(node)
    if (source && current !== source) node.nodeValue = source
    return
  }

  if (hasHan(current)) textNodeSources.set(node, current)
  const source = textNodeSources.get(node)
  if (!source) return

  const translated = tt(source, undefined, lang)
  if (translated !== current) node.nodeValue = translated
}

function translateAttrs(el, lang) {
  if (closestSkipsAttrTranslation(el)) return
  const sources = attrSourceFor(el)
  for (const attr of TRANSLATABLE_ATTRS) {
    if (!el.hasAttribute(attr)) continue
    const current = el.getAttribute(attr) || ''

    if (!shouldUseEnglish(lang)) {
      if (sources[attr] && current !== sources[attr]) el.setAttribute(attr, sources[attr])
      continue
    }

    if (hasHan(current)) sources[attr] = current
    if (!sources[attr]) continue

    const translated = tt(sources[attr], undefined, lang)
    if (translated !== current) el.setAttribute(attr, translated)
  }
}

function translateTree(root, lang = currentLanguage()) {
  if (!root) return

  if (root.nodeType === Node.TEXT_NODE) {
    translateTextNode(root, lang)
    return
  }

  if (root.nodeType !== Node.ELEMENT_NODE && root.nodeType !== Node.DOCUMENT_FRAGMENT_NODE) return
  if (root.nodeType === Node.ELEMENT_NODE && closestSkipsAttrTranslation(root)) return

  if (root.nodeType === Node.ELEMENT_NODE) translateAttrs(root, lang)

  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT)
  let node = walker.nextNode()
  while (node) {
    if (node.nodeType === Node.TEXT_NODE) {
      translateTextNode(node, lang)
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      translateAttrs(node, lang)
    }
    node = walker.nextNode()
  }
}

function scheduleRootTranslation(root) {
  const state = rootStates.get(root)
  if (!state || state.scheduled) return
  state.scheduled = true
  queueMicrotask(() => {
    state.scheduled = false
    state.observer.disconnect()
    translateTree(root)
    state.observer.observe(root, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: TRANSLATABLE_ATTRS,
    })
  })
}

function mountTranslationRoot(root) {
  if (rootStates.has(root)) return
  const observer = new MutationObserver(() => scheduleRootTranslation(root))
  rootStates.set(root, { observer, scheduled: false })
  translateTree(root)
  observer.observe(root, {
    childList: true,
    subtree: true,
    characterData: true,
    attributes: true,
    attributeFilter: TRANSLATABLE_ATTRS,
  })
}

function unmountTranslationRoot(root) {
  const state = rootStates.get(root)
  if (!state) return
  state.observer.disconnect()
  rootStates.delete(root)
}

export function installI18nRuntime(app, i18n) {
  app.config.globalProperties.$tt = tt
  app.provide('tt', tt)
  app.directive('translate-root', {
    mounted: mountTranslationRoot,
    updated: scheduleRootTranslation,
    unmounted: unmountTranslationRoot,
  })

  const rerenderRoots = () => {
    nextTick(() => {
      for (const root of rootStates.keys()) scheduleRootTranslation(root)
    })
  }

  watch(() => i18n.global.locale.value, rerenderRoots)
  window.addEventListener('og:language-change', rerenderRoots)
  nextTick(() => {
    if (document.body) mountTranslationRoot(document.body)
  })
}
