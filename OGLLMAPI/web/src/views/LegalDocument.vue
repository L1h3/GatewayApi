<template>
  <main class="legal-page">
    <header class="legal-header">
      <RouterLink class="legal-brand" to="/">
        <img class="legal-logo" src="/og-logo.svg?v=20260423-g" alt="OG AI Center" />
        <span>OG AI Center</span>
      </RouterLink>
      <nav class="legal-tabs" :aria-label="t('legal.navAria')">
        <RouterLink to="/terms" :class="{ active: activeKey === 'terms' }">{{ t('legal.tabs.terms') }}</RouterLink>
        <RouterLink to="/privacy" :class="{ active: activeKey === 'privacy' }">{{ t('legal.tabs.privacy') }}</RouterLink>
        <RouterLink to="/billing-terms" :class="{ active: activeKey === 'billing' }">{{ t('legal.tabs.billing') }}</RouterLink>
      </nav>
    </header>

    <section class="legal-shell">
      <div class="legal-title-block">
        <p class="legal-eyebrow">Legal Notice</p>
        <h1>{{ documentTitle }}</h1>
        <p>{{ documentIntro }}</p>
      </div>
      <article class="legal-content" v-html="documentHtml"></article>
    </section>

    <footer class="legal-footer">
      <span>{{ t('legal.footer.company') }}</span>
      <a href="mailto:notes@og.tech">{{ t('legal.footer.email', { email: 'notes@og.tech' }) }}</a>
      <a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer">苏ICP备2025220215号-1</a>
    </footer>
  </main>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import termsText from '../../../docs/legal/用户服务协议.md?raw'
import privacyText from '../../../docs/legal/隐私政策.md?raw'
import billingText from '../../../docs/legal/充值订阅与退款规则.md?raw'
import termsTextEn from '../../../docs/legal/en/user-service-agreement.md?raw'
import privacyTextEn from '../../../docs/legal/en/privacy-policy.md?raw'
import billingTextEn from '../../../docs/legal/en/billing-refund-rules.md?raw'

const route = useRoute()
const { t, locale } = useI18n()

const documents = {
  terms: {
    titleKey: 'legal.terms.title',
    introKey: 'legal.terms.intro',
    text: {
      zh: termsText,
      en: termsTextEn,
    },
  },
  privacy: {
    titleKey: 'legal.privacy.title',
    introKey: 'legal.privacy.intro',
    text: {
      zh: privacyText,
      en: privacyTextEn,
    },
  },
  billing: {
    titleKey: 'legal.billing.title',
    introKey: 'legal.billing.intro',
    text: {
      zh: billingText,
      en: billingTextEn,
    },
  },
}

const activeKey = computed(() => {
  if (route.path === '/privacy') return 'privacy'
  if (route.path === '/billing-terms') return 'billing'
  return 'terms'
})

const currentDocument = computed(() => documents[activeKey.value])
const currentLang = computed(() => (locale.value === 'en' ? 'en' : 'zh'))
const documentTitle = computed(() => t(currentDocument.value.titleKey))
const documentIntro = computed(() => t(currentDocument.value.introKey))
const documentHtml = computed(() => renderMarkdown(currentDocument.value.text[currentLang.value]))

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

function normalizeHref(href) {
  if (/^https?:\/\//i.test(href)) return href
  const normalized = href.toLowerCase()
  if (href.includes('隐私政策') || normalized.includes('privacy')) return '#/privacy'
  if (
    href.includes('充值订阅') ||
    href.includes('充值与退款') ||
    normalized.includes('billing') ||
    normalized.includes('refund')
  ) return '#/billing-terms'
  if (href.includes('用户服务协议') || normalized.includes('user-service') || normalized.includes('terms')) return '#/terms'
  return '#/terms'
}

function renderInline(text) {
  let html = escapeHtml(text)
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, label, href) => {
    const safeHref = escapeHtml(normalizeHref(href))
    const isExternal = /^https?:\/\//i.test(href)
    const target = isExternal ? ' target="_blank" rel="noopener noreferrer"' : ''
    return `<a href="${safeHref}"${target}>${label}</a>`
  })
  return html
}

function splitTableLine(line) {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map(cell => cell.trim())
}

function isTableSeparator(line) {
  return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line)
}

function closeList(state) {
  if (!state.listType) return ''
  const html = `</${state.listType}>`
  state.listType = ''
  return html
}

function renderMarkdown(markdown) {
  const lines = markdown.split(/\r?\n/)
  const state = { listType: '' }
  let html = ''

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      html += closeList(state)
      continue
    }

    if (trimmed === '---') {
      html += closeList(state)
      html += '<hr />'
      continue
    }

    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/)
    if (heading) {
      html += closeList(state)
      const level = heading[1].length
      html += `<h${level}>${renderInline(heading[2])}</h${level}>`
      continue
    }

    if (trimmed.startsWith('|') && isTableSeparator(lines[i + 1] || '')) {
      html += closeList(state)
      const headers = splitTableLine(trimmed)
      i += 2
      const rows = []
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(splitTableLine(lines[i]))
        i++
      }
      i--
      html += '<div class="legal-table-wrap"><table><thead><tr>'
      html += headers.map(cell => `<th>${renderInline(cell)}</th>`).join('')
      html += '</tr></thead><tbody>'
      html += rows.map(row => `<tr>${row.map(cell => `<td>${renderInline(cell)}</td>`).join('')}</tr>`).join('')
      html += '</tbody></table></div>'
      continue
    }

    const bullet = trimmed.match(/^[-*]\s+(.+)$/)
    if (bullet) {
      if (state.listType !== 'ul') {
        html += closeList(state)
        state.listType = 'ul'
        html += '<ul>'
      }
      html += `<li>${renderInline(bullet[1])}</li>`
      continue
    }

    const ordered = trimmed.match(/^\d+\.\s+(.+)$/)
    if (ordered) {
      if (state.listType !== 'ol') {
        html += closeList(state)
        state.listType = 'ol'
        html += '<ol>'
      }
      html += `<li>${renderInline(ordered[1])}</li>`
      continue
    }

    if (trimmed.startsWith('>')) {
      html += closeList(state)
      html += `<blockquote>${renderInline(trimmed.replace(/^>\s?/, ''))}</blockquote>`
      continue
    }

    html += closeList(state)
    html += `<p>${renderInline(trimmed)}</p>`
  }

  html += closeList(state)
  return html
}
</script>

<style scoped>
.legal-page {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  background: #f5f5f7;
  color: var(--color-text-primary);
}

.legal-header {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 16px max(24px, calc((100vw - 1080px) / 2));
  background: rgba(255, 255, 255, 0.92);
  border-bottom: 1px solid var(--color-border);
  backdrop-filter: blur(14px);
}

.legal-brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--color-text-primary);
  font-weight: 800;
  text-decoration: none;
  white-space: nowrap;
}

.legal-logo {
  width: 30px;
  height: 30px;
  border-radius: 8px;
}

.legal-tabs {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  overflow-x: auto;
}

.legal-tabs a {
  flex: 0 0 auto;
  padding: 7px 10px;
  border-radius: 6px;
  color: var(--color-text-secondary);
  font-size: 13px;
  font-weight: 700;
  text-decoration: none;
}

.legal-tabs a:hover,
.legal-tabs a.active {
  color: var(--color-primary-dark);
  background: var(--color-primary-bg);
}

.legal-shell {
  flex: 1 0 auto;
  width: min(1080px, calc(100vw - 32px));
  margin: 28px auto 36px;
}

.legal-title-block {
  padding: 24px 0 18px;
}

.legal-eyebrow {
  margin: 0 0 8px;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
}

.legal-title-block h1 {
  margin: 0;
  color: var(--color-text-primary);
  font-size: 32px;
  line-height: 1.2;
}

.legal-title-block p:last-child {
  max-width: 720px;
  margin: 10px 0 0;
  color: var(--color-text-secondary);
  font-size: 14px;
  line-height: 1.8;
}

.legal-content {
  padding: 28px 34px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  box-shadow: var(--shadow-level1);
}

.legal-content :deep(h1) {
  margin: 0 0 18px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--color-border-light);
  font-size: 24px;
}

.legal-content :deep(h2) {
  margin: 28px 0 12px;
  font-size: 19px;
}

.legal-content :deep(h3) {
  margin: 22px 0 10px;
  font-size: 16px;
}

.legal-content :deep(h4) {
  margin: 18px 0 8px;
  font-size: 14px;
}

.legal-content :deep(p),
.legal-content :deep(li),
.legal-content :deep(td),
.legal-content :deep(th),
.legal-content :deep(blockquote) {
  color: var(--color-text-secondary);
  font-size: 14px;
  line-height: 1.85;
}

.legal-content :deep(p) {
  margin: 8px 0;
}

.legal-content :deep(ul),
.legal-content :deep(ol) {
  padding-left: 22px;
  margin: 8px 0 14px;
}

.legal-content :deep(a) {
  color: var(--color-primary-dark);
  font-weight: 700;
  text-decoration: none;
}

.legal-content :deep(a:hover) {
  text-decoration: underline;
}

.legal-content :deep(code) {
  padding: 2px 5px;
  border-radius: 4px;
  background: var(--color-bg-secondary);
  color: var(--color-primary-dark);
  font-family: var(--font-mono);
  font-size: 12px;
}

.legal-content :deep(blockquote) {
  margin: 14px 0;
  padding: 12px 14px;
  border-left: 3px solid var(--color-primary);
  border-radius: 0 6px 6px 0;
  background: var(--color-primary-bg);
}

.legal-content :deep(hr) {
  height: 1px;
  margin: 34px 0;
  border: none;
  background: var(--color-border);
}

.legal-content :deep(.legal-table-wrap) {
  overflow-x: auto;
  margin: 14px 0 18px;
}

.legal-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  min-width: 560px;
}

.legal-content :deep(th),
.legal-content :deep(td) {
  padding: 9px 11px;
  border: 1px solid var(--color-border-light);
  text-align: left;
  vertical-align: top;
}

.legal-content :deep(th) {
  background: var(--color-bg-hover);
  color: var(--color-text-primary);
  font-weight: 800;
}

.legal-footer {
  flex: 0 0 auto;
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px 16px;
  width: min(1080px, calc(100vw - 32px));
  margin: 0 auto;
  padding: 18px 0 34px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.6;
}

.legal-footer a {
  color: inherit;
  text-decoration: none;
}

.legal-footer a:hover,
.legal-footer a:focus-visible {
  color: var(--color-primary-dark);
  outline: none;
}

@media (max-width: 720px) {
  .legal-header {
    align-items: flex-start;
    flex-direction: column;
    padding: 14px 16px;
  }

  .legal-shell {
    width: min(100vw - 20px, 1080px);
    margin-top: 14px;
  }

  .legal-footer {
    width: min(100vw - 20px, 1080px);
  }

  .legal-title-block h1 {
    font-size: 26px;
  }

  .legal-content {
    padding: 20px 18px;
  }
}
</style>
