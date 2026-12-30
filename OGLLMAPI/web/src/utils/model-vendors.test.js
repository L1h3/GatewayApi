import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { buildModelVendorTabs, getModelVendor, modelVendorLabel } from './model-vendors.js'

test('模型厂家识别优先使用模型品牌而不是 API 适配格式', () => {
  assert.equal(getModelVendor({ model_id: 'viduq3-pro-textTovideo-720p', provider: 'dmxapi' }), 'vidu')
  assert.equal(getModelVendor({ model_id: 'kling-v3', provider: 'kling' }), 'kling')
  assert.equal(getModelVendor({ model_id: 'text-embedding-3-small', provider: 'openai' }), 'openai')
  assert.equal(getModelVendor({ model_id: 'bge-m3', provider: 'openai' }), 'baai')
  assert.equal(getModelVendor({ model_id: 'private-video-model', provider: 'openai' }), 'other')
})

test('路由到 DMX 的 Vidu 档案仍按 Vidu 厂家归类', () => {
  const model = {
    model_id: 'video-pro-720p',
    provider_channels: [
      { channel_provider: 'dmxapi', protocol_profile: 'dmx_vidu_text2video' },
    ],
  }

  assert.equal(getModelVendor(model), 'vidu')
  assert.equal(modelVendorLabel(model), 'Vidu')
})

test('厂家筛选标签包含 Kling 和 Vidu，其他只保留真正未知的模型', () => {
  const tabs = buildModelVendorTabs([
    { model_id: 'kling-v3' },
    { model_id: 'viduq2' },
    { model_id: 'text-embedding-3-small' },
    { model_id: 'private-model' },
  ])

  assert.deepEqual(tabs.map(tab => tab.key), ['openai', 'kling', 'vidu', 'other'])
  assert.equal(tabs.find(tab => tab.key === 'kling')?.label, 'Kling')
  assert.equal(tabs.find(tab => tab.key === 'vidu')?.label, 'Vidu')
  assert.equal(tabs.find(tab => tab.key === 'other')?.count, 1)
})

test('模型市场不再展示 API 格式筛选，后台模型管理复用统一厂家识别', async () => {
  const [marketSource, publishedSource] = await Promise.all([
    readFile(new URL('../views/ModelMarket.vue', import.meta.url), 'utf8'),
    readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8'),
  ])

  assert.doesNotMatch(marketSource, /API 格式/)
  assert.doesNotMatch(marketSource, /activeProvider/)
  assert.match(marketSource, /buildModelVendorTabs/)
  assert.match(publishedSource, /buildModelVendorTabs/)
  assert.doesNotMatch(publishedSource, /const vendorRules =/)
})
