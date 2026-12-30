import { createI18n } from 'vue-i18n'
import zh from './zh.js'
import en from './en.js'
import {
  languageToHtmlLang,
  normalizeLanguage,
  resolveInitialLanguage,
  saveLanguagePreference,
} from '../utils/language.js'

export const supportedLanguages = [
  { value: 'zh', htmlLang: 'zh-CN', labelKey: 'lang.zh' },
  { value: 'en', htmlLang: 'en', labelKey: 'lang.en' },
]

const initialLang = resolveInitialLanguage()

const i18n = createI18n({
  legacy: false,
  locale: initialLang,
  fallbackLocale: 'zh',
  messages: { zh, en },
})

document.documentElement.setAttribute('lang', languageToHtmlLang(initialLang))

export default i18n
export { normalizeLanguage }

export function setLanguage(lang) {
  const normalized = saveLanguagePreference(lang)
  i18n.global.locale.value = normalized
  document.documentElement.setAttribute('lang', languageToHtmlLang(normalized))
  window.dispatchEvent(new CustomEvent('og:language-change', { detail: { lang: normalized } }))
}

export function getCurrentLanguage() {
  return i18n.global.locale.value
}
