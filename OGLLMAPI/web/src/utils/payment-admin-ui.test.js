import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('支付管理筛选栏移除支付方式过滤并统一控件尺寸', async () => {
  const source = await read('../views/PaymentAdmin.vue')

  assert.doesNotMatch(source, /v-model="filters\.payment_method"/)
  assert.doesNotMatch(source, /:options="methodOptions"/)
  assert.doesNotMatch(source, /const methodOptions =/)
  assert.doesNotMatch(source, /payment_method:\s*filters\.value\.payment_method/)

  assert.match(source, /class="export-btn"/)
  assert.match(source, /class="filter-actions"/)
  assert.match(source, /--payment-filter-height:\s*36px/)
  assert.match(source, /--payment-keyword-column:\s*minmax\(300px,\s*380px\)/)
  assert.match(source, /--payment-select-column:\s*minmax\(150px,\s*220px\)/)
  assert.match(source, /\.filters\s*\{[^}]*grid-template-columns:\s*var\(--payment-keyword-column\)\s*var\(--payment-select-column\)\s*var\(--payment-keyword-column\)\s*max-content/s)
  assert.match(source, /\.filter-actions\s*\{[^}]*grid-template-columns:\s*repeat\(2,\s*74px\);[^}]*gap:\s*10px/s)
  assert.match(source, /\.filter-actions \.filter-btn\s*\{[^}]*width:\s*74px/s)
  assert.match(source, /\.filters :deep\(\.ds-trigger\),/)
  assert.match(source, /\.filters :deep\(\.el-date-editor\.el-input__wrapper\)/)
})
