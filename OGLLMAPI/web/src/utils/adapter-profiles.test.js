import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  normalizeProviderAdapter,
  supportsModelAutoSync,
  getEndpointOptions,
  getProtocolProfileOptions,
  getDefaultProtocolProfile,
  getSkuSpecification,
  publicContractProfileForUpstreamAdapter,
  publicContractLabel,
  capabilityLabel,
  adapterGuidance,
  connectionTypeGuidance,
  connectionTypeLabel,
} from './adapter-profiles.js'

test('历史 OpenAI 兼容供应商在界面归一为一个适配器', () => {
  assert.equal(normalizeProviderAdapter('deepseek'), 'openai')
  assert.equal(normalizeProviderAdapter('custom'), 'openai')
})

test('标准 OpenAI 兼容能力会自动选用已验证的通用转换规则', () => {
  assert.deepEqual(getProtocolProfileOptions('openai', 'chat_completions').map(item => item.value), ['openai_chat'])
  assert.equal(getDefaultProtocolProfile('openai', 'embeddings', ''), 'openai_embedding')
  assert.equal(capabilityLabel('responses'), '异步媒体任务')
})

test('Kling 图片默认通过异步媒体任务档案接入', () => {
  assert.deepEqual(getEndpointOptions('kling').map(item => item.value), ['responses'])
  assert.deepEqual(getProtocolProfileOptions('kling', 'responses').map(item => item.value), ['kling_text2image'])
})

test('Vidu 的统一异步任务只暴露三个已实现媒体档案', () => {
  assert.deepEqual(getProtocolProfileOptions('vidu', 'responses').map(item => item.value), [
    'vidu_text2video', 'vidu_img2video', 'vidu_text2image',
  ])
})

test('上游适配方式提供少量 SKU 规格和线性计费参数，而不是完整请求字段表', () => {
  assert.deepEqual(getSkuSpecification('vidu_text2video'), {
    resolutionOptions: ['540p', '720p', '1080p'],
    duration: { min: 1, max: 16, step: 1, default: 5 },
    pricingMode: 'second',
    specificationHint: '清晰度为固定规格；用户只能调整时长，按秒计费。',
  })
  assert.equal(getSkuSpecification('openai_chat'), null)
})

test('DMX 的 Vidu 转发与 Vidu 原厂使用同一模型调用规范', () => {
  assert.deepEqual(getProtocolProfileOptions('dmxapi', 'responses').map(item => item.value), [
    'responses_default', 'dmx_responses_image', 'dmx_vidu_text2video',
  ])
  assert.equal(publicContractProfileForUpstreamAdapter('dmx_vidu_text2video'), 'vidu_text2video')
  assert.equal(publicContractLabel('dmx_vidu_text2video'), 'Vidu 文生视频')
  assert.deepEqual(getSkuSpecification('dmx_vidu_text2video'), getSkuSpecification('vidu_text2video'))
})

test('DMX Responses 图片适配对外使用异步图片任务调用规范', () => {
  assert.equal(publicContractProfileForUpstreamAdapter('dmx_responses_image'), 'dmx_responses_image')
  assert.equal(publicContractLabel('dmx_responses_image'), '异步图片任务')
})

test('已有档案优先保留，新增 Kling 模型使用默认档案', () => {
  assert.equal(getDefaultProtocolProfile('kling', 'responses', ''), 'kling_text2image')
  assert.equal(getDefaultProtocolProfile('vidu', 'responses', 'vidu_img2video'), 'vidu_img2video')
})

test('Vidu 与 Kling 原生适配器不使用通用模型列表自动同步', () => {
  assert.equal(supportsModelAutoSync('openai'), true)
  assert.equal(supportsModelAutoSync('openai', false), false)
  assert.equal(supportsModelAutoSync('vidu'), false)
  assert.equal(supportsModelAutoSync('kling'), false)
})

test('渠道管理按平台能力选择，平台调用接口只读并展示上游实现方式', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')
  assert.match(source, /连接类型/)
  assert.match(source, /平台能力/)
  assert.match(source, /平台调用接口/)
  assert.match(source, /上游实现方式/)
  assert.match(source, /当前渠道自动匹配/)
  assert.match(source, /adapterGuide/)
})

test('连接类型说明帮助管理员按上游协议判断，DMX 仍走 OpenAI 兼容', () => {
  assert.equal(connectionTypeLabel('deepseek'), 'OpenAI 兼容')
  assert.match(connectionTypeGuidance('openai'), /当前选择：OpenAI 兼容/)
  assert.match(connectionTypeGuidance('openai'), /DMX/)
  assert.match(connectionTypeGuidance('vidu'), /仅用于直连 Vidu 官方 API/)
  assert.match(connectionTypeGuidance('kling'), /仅用于直连 Kling 官方图片 API/)
})

test('没有可用转换规则时明确提示需要新增适配器', () => {
  assert.equal(adapterGuidance('custom', 'responses', '').state, 'needs_adapter')
  assert.equal(adapterGuidance('vidu', 'responses', 'vidu_text2video').state, 'ready')
})

test('已发布模型使用模型调用规范，不重复配置渠道适配方式', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')
  assert.match(source, /平台调用入口/)
  assert.match(source, /模型调用规范/)
  assert.match(source, /用户调用规范/)
  assert.match(source, /已归一/)
  assert.match(source, /查看详情/)
  assert.match(source, /protocolProfileLabel/)
  assert.doesNotMatch(source, /v-model="form\.contract_profile"/)
  assert.doesNotMatch(source, /contractProfileOptions/)
  assert.doesNotMatch(source, /<label>调用协议<\/label>/)
})
