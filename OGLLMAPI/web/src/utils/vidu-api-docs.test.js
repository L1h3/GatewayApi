import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const view = () => readFile(new URL('../views/ApiDocs.vue', import.meta.url), 'utf8')

test('接入文档提供 Vidu 适配器的统一平台调用示例', async () => {
  const source = await view()

  assert.match(source, /Vidu 原生媒体/)
  assert.match(source, /viduSubmitLabel/)
  assert.match(source, /viduSubmitCurl/)
  assert.match(source, /viduTaskStatusCurl/)
  assert.match(source, /\/v1\/responses/)
  assert.doesNotMatch(source, /api\.vidu\.cn\/ent\/v2/)
})

test('接入文档从公开模型目录展示 SKU 参数契约与计费说明', async () => {
  const source = await view()

  assert.match(source, /GET \/v1\/models/)
  assert.match(source, /parameter_contract/)
  assert.match(source, /固定参数可省略，平台会补齐；传入不同值将直接返回 HTTP 400/)
  assert.match(source, /getApiKeyModels/)
  assert.match(source, /fixedParameterSummary/)
  assert.match(source, /pricingSummary/)
})

test('Vidu 文档使用对外模型 ID，并完整列出平台请求和异步响应字段', async () => {
  const source = await view()

  assert.match(source, /对外模型 ID（发布 SKU）/)
  assert.match(source, /"model": "\$\{model\.value\}"/)
  assert.match(source, /currentApiReference\.request_fields/)
  assert.match(source, /currentApiReference\.input_fields/)
  assert.match(source, /currentApiReference\.response_fields/)
  assert.match(source, /currentApiReference\.task_fields/)
  assert.match(source, /publicParameterRows/)
  assert.match(source, /当前 SKU 不支持/)
})
