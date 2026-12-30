import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('模型能力文档按发布模型组织，而非按渠道或渠道内部模型名组织', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /已发布模型/)
  assert.match(source, /vidu_text2video/)
  assert.match(source, /vidu_text2image/)
  assert.match(source, /modelPublicId\(document\.model\)/)
})

test('模型能力文档只展示可调用模型，同时保留 API Key 可用模型', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /function isCallableDocsModel\(model = \{\}\)/)
  assert.match(source, /model\?\.key_available/)
  assert.match(source, /model\?\.docs_source === 'key'/)
  assert.match(source, /\.filter\(isCallableDocsModel\)/)
  assert.match(source, /model\?\.is_published === false/)
  assert.match(source, /model\?\.status === 'unavailable'/)
})

test('模型能力文档按工具接入、具体文本模型、图片和视频分级', async () => {
  const source = await read('../components/CapabilityDocs.vue')
  const toolsGroupIndex = source.indexOf("id: 'tools'")
  const textGroupIndex = source.indexOf("id: 'text'")

  assert.match(source, /工具接入/)
  assert.match(source, /文本模型/)
  assert.ok(toolsGroupIndex >= 0)
  assert.ok(textGroupIndex >= 0)
  assert.ok(toolsGroupIndex < textGroupIndex)
  assert.doesNotMatch(source, /id: 'text_protocol',\n\s+label: '通用请求格式'/)
  assert.match(source, /textModels/)
  assert.match(source, /text-model:\$\{id\}/)
  assert.match(source, /countLabel: `\$\{textModelEntries\.length\} 个模型`/)
  assert.match(source, /图片模型/)
  assert.match(source, /视频模型/)
  assert.match(source, /向量模型/)
  assert.match(source, /OpenAI 请求格式/)
  assert.match(source, /Claude 请求格式/)
  assert.match(source, /Gemini 请求格式/)
  assert.doesNotMatch(source, /DMX 请求格式/)
  assert.doesNotMatch(source, /<h3>调用目录<\/h3>/)
  assert.match(source, /import TextProtocolDocs from '\.\/TextProtocolDocs\.vue'/)
  assert.match(source, /<TextProtocolDocs/)
  assert.match(source, /embedded/)
  assert.match(source, /const selectedProtocol = ref\(''\)/)
  assert.match(source, /:aria-expanded="isGroupExpanded\(group.id\)"/)
  assert.match(source, /function openProtocolDocs\(protocol\)/)
})

test('模型能力文档包含向量和 OpenAI 兼容图像模型的专用接口页', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /openai_embedding/)
  assert.match(source, /openai_image/)
  assert.match(source, /\/v1\/embeddings/)
  assert.match(source, /\/v1\/images\/generations/)
  assert.match(source, /syncCodeLanguage/)
  assert.match(source, /syncRequestRows/)
  assert.match(source, /syncResponseRows/)
  assert.match(source, /usesMinimalImagePayload/)
  assert.match(source, /gpt-image-2/)
  assert.match(source, /usesMinimalImagePayload\(activeModelId\.value\)/)
  assert.match(source, /b64_json: 'iVBORw0KGgoAAAANSUhEUgAA\.\.\.'/)
})

test('模型能力文档包含重排序模型的专用接口页', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /openai_rerank/)
  assert.match(source, /重排序模型/)
  assert.match(source, /\/v1\/rerank/)
  assert.match(source, /relevance_score/)
  assert.match(source, /return_documents/)
  assert.match(source, /category === 'rerank'/)
  assert.match(source, /\['rerank', '重排序模型'\]/)
  assert.match(source, /top_n: 2/)
})

test('Kling 图片文档说明通过平台异步任务提交', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /kling_text2image/)
  assert.match(source, /mode: 'async'/)
  assert.match(source, /endpoint: '\/v1\/responses'/)
  assert.match(source, /Kling 原厂图片生成为长耗时任务/)
  assert.match(source, /通过平台统一 Responses 接口提交图片任务/)
  assert.match(source, /task_id/)
})

test('Responses 图片适配模型对外展示异步图片任务接口', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /dmx_responses_image/)
  assert.match(source, /适用于 DMX\/Wan\/Seedream 等长耗时图片模型/)
  assert.match(source, /endpoint: '\/v1\/responses'/)
  assert.match(source, /异步图像任务/)
  assert.match(source, /通过平台统一 Responses 接口提交异步图像任务/)
  assert.match(source, /if \(explicitProfile\.includes\('dmx_responses_image'\)\) return 'dmx_responses_image'/)
})

test('接入文档按公开契约归类图片与向量模型，不把所有图片都归到 Vidu', async () => {
  const source = await read('../views/ApiDocs.vue')

  assert.match(source, /profile\.includes\('openai_embedding'\)/)
  assert.match(source, /profile\.includes\('openai_image'\)/)
  assert.match(source, /protocol_profile: 'openai_embedding'/)
  assert.match(source, /protocol_profile: 'openai_image'/)
  assert.match(source, /profile\.includes\('dmx_responses_image'\)/)
  assert.match(source, /return \{ category: 'image', protocol_profile: 'dmx_responses_image' \}/)
})

test('模型能力文档为每个已发布文本模型生成带 key 和 model 的可复制接入文档', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /文本模型接入文档/)
  assert.doesNotMatch(source, /复制前检查/)
  assert.doesNotMatch(source, /请先用 <code>GET \{\{ baseOrigin \}\}\/v1\/models<\/code>/)
  assert.match(source, /:model-id="activeTextModelId"/)
  assert.match(source, /:api-key="apiKey"/)
  assert.match(source, /textModelProtocol/)
})

test('模型能力文档提供完整的请求、响应与四种语言示例', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /请求字段/)
  assert.match(source, /创建任务 · 响应字段/)
  assert.match(source, /查询任务/)
  assert.match(source, /TypeScript/)
  assert.match(source, /Python/)
  assert.match(source, /Java/)
  assert.match(source, /按实际值计费/)
})

test('通用异步媒体文档为 wan 视频模型展示真实可用的请求参数', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /responses_media/)
  assert.match(source, /isWanMediaModel/)
  assert.match(source, /'size', '1280\*720'/)
  assert.match(source, /'duration', 5/)
  assert.match(source, /'prompt_extend', true/)
  assert.match(source, /'watermark', false/)
  assert.match(source, /addExampleDefault\(parameters, fixedNames, 'seed', 0\)/)
})

test('通用快速开始不再把 responses_media 展示成供应商专属媒体文档', async () => {
  const source = await read('../views/ApiDocs.vue')

  assert.match(source, /异步媒体模型使用独立能力文档/)
  assert.match(source, /responses_media: '异步媒体任务'/)
  assert.match(source, /供应商原厂地址/)
  assert.match(source, /profile\.includes\('responses_media'\)/)
  assert.doesNotMatch(source, /Vidu 原生媒体模型使用独立能力文档/)
  assert.doesNotMatch(source, /不要填写或请求 Vidu 原厂地址/)
})

test('模型能力文档将请求体、SKU 规格和可选字段合并为一张请求字段表', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /const requestRows = computed/)
  assert.match(source, /v-for="field in requestRows"/)
  assert.doesNotMatch(source, /<h4>规格与可选参数<\/h4>/)
  assert.match(source, /所有字段均位于 JSON 请求体顶层/)
})

test('模型能力文档使用发布模型的原生字段，不要求用户了解内部请求包装', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.match(source, /prompt:/)
  assert.doesNotMatch(source, /平台格式如何转换为 Vidu 请求/)
})

test('模型能力文档按创建和查询两个动作组织调用、请求与响应', async () => {
  const source = await read('../components/CapabilityDocs.vue')

  assert.doesNotMatch(source, /hero-contract-badge/)
  assert.doesNotMatch(source, /复制地址/)
  assert.doesNotMatch(source, /output: \[\], usage: \{\}/)
  assert.match(source, /<span class="section-index">03<\/span><h3>创建任务 · 调用方式<\/h3>/)
  assert.match(source, /<span class="section-index">04<\/span><h3>创建任务 · 请求字段<\/h3>/)
  assert.match(source, /<span class="section-index">05<\/span><h3>创建任务 · 响应字段<\/h3>/)
  assert.match(source, /<span class="section-index">06<\/span><h3>查询任务<\/h3>/)
  assert.match(source, /调用方式 · 查询任务/)
  assert.match(source, /const queryRequestFields = \[/)
  assert.match(source, /const queryCodeExample = computed/)
  assert.match(source, /submitResponseRows/)
  assert.match(source, /taskResponseRows/)
  assert.match(source, /上游任务 ID、原始回包与渠道积分不会作为公开字段返回/)
})

test('快速开始不再渲染 Vidu 的泛化 Responses 示例', async () => {
  const source = await read('../views/ApiDocs.vue')

  assert.match(source, /docsMode = ref\('capabilities'\)/)
  assert.match(source, /异步媒体模型使用独立能力文档/)
  assert.match(source, /<CapabilityDocs/)
  assert.doesNotMatch(source, /docs-view-switch/)
  assert.doesNotMatch(source, />通用快速开始<\/button>/)
  assert.doesNotMatch(source, /Vidu 原生媒体模型使用独立能力文档/)
})

test('模型市场可以直达指定模型文档，文档页按 URL 模型自动选中', async () => {
  const [apiDocs, market] = await Promise.all([
    read('../views/ApiDocs.vue'),
    read('../views/ModelMarket.vue'),
  ])

  assert.match(market, /function openDocs\(model\)/)
  assert.match(market, /router\.push\(\{ path: '\/docs', query: \{ model: model\.model_name \} \}\)/)
  assert.match(apiDocs, /useRoute/)
  assert.match(apiDocs, /requestedModelId/)
  assert.match(apiDocs, /:initial-model-id="selectedModel"/)
  assert.match(apiDocs, /docsMode\.value = 'capabilities'/)
})
