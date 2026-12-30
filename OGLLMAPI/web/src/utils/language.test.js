import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  detectPreferredLanguage,
  getAcceptLanguageHeader,
  getActiveLanguage,
  languageToHtmlLang,
  normalizeLanguage,
  resolveInitialLanguage,
} from './language.js'

function storageWith(value) {
  return {
    getItem(key) {
      return key === 'lang' ? value : null
    },
  }
}

test('normalizes supported language tags', () => {
  assert.equal(normalizeLanguage('en-US'), 'en')
  assert.equal(normalizeLanguage('zh-Hant'), 'zh')
  assert.equal(normalizeLanguage('fr-FR'), 'zh')
})

test('detects Chinese browsers as Chinese', () => {
  assert.equal(detectPreferredLanguage({ languages: ['zh-CN', 'en-US'] }), 'zh')
  assert.equal(detectPreferredLanguage({ language: 'zh-TW' }), 'zh')
})

test('defaults unsupported non-Chinese browsers to English', () => {
  assert.equal(detectPreferredLanguage({ languages: ['en-US', 'zh-CN'] }), 'en')
  assert.equal(detectPreferredLanguage({ languages: ['fr-FR'] }), 'en')
})

test('uses saved language before browser language', () => {
  assert.equal(
    resolveInitialLanguage({
      storage: storageWith('zh'),
      navigator: { languages: ['en-US'] },
    }),
    'zh',
  )
})

test('uses document language for active language when no saved preference exists', () => {
  assert.equal(
    getActiveLanguage({
      storage: storageWith(''),
      document: { documentElement: { getAttribute: () => 'en' } },
      navigator: { languages: ['zh-CN'] },
    }),
    'en',
  )
})

test('formats html lang and accept-language headers', () => {
  assert.equal(languageToHtmlLang('zh'), 'zh-CN')
  assert.equal(languageToHtmlLang('en'), 'en')
  assert.equal(getAcceptLanguageHeader('zh'), 'zh-CN,zh;q=0.9')
  assert.equal(getAcceptLanguageHeader('en'), 'en-US,en;q=0.9')
})
