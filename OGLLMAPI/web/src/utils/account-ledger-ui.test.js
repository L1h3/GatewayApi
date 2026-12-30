import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('财务流水筛选控件使用统一紧凑尺寸', async () => {
  const source = await read('../views/AccountLedger.vue')

  assert.match(source, /class="export-btn"/)
  assert.match(source, /class="filter-row filter-row-main"/)
  assert.match(source, /class="filter-row filter-row-date"/)
  assert.match(source, /class="filter-actions"/)
  assert.match(source, /--ledger-filter-height:\s*36px/)
  assert.match(source, /--ledger-keyword-column:\s*minmax\(300px,\s*1\.45fr\)/)
  assert.match(source, /--ledger-filter-column:\s*minmax\(140px,\s*0\.75fr\)/)
  assert.match(source, /\.filters\s*\{[^}]*grid-template-columns:\s*var\(--ledger-keyword-column\)\s*repeat\(4,\s*var\(--ledger-filter-column\)\)/s)
  assert.match(source, /\.filter-row\s*\{\s*display:\s*contents/)
  assert.match(source, /\.filter-actions\s*\{\s*display:\s*grid;\s*grid-template-columns:\s*repeat\(2,\s*74px\);\s*gap:\s*10px/)
  assert.match(source, /\.filters :deep\(\.ds-trigger\),/)
  assert.match(source, /\.filters :deep\(\.el-date-editor\.el-input__wrapper\)/)
  assert.match(source, /white-space:\s*nowrap/)
})

test('财务流水导出过滤空参数', async () => {
  const source = await read('../api/index.js')

  assert.match(source, /export const exportAccountLedger = params =>/)
  assert.match(source, /Object\.entries\(params \|\| \{\}\)\.filter\(\(\[, value\]\) => value !== undefined && value !== null && value !== ''\)/)
  assert.match(source, /`\/api\/admin\/account-ledger\/export\$\{qs \? `\?\$\{qs\}` : ''\}`/)
})
