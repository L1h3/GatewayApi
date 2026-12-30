export const universalEndpointOptions = [
  { value: 'chat_completions', label: '对话 · /v1/chat/completions' },
  { value: 'embeddings', label: '向量 · /v1/embeddings' },
  { value: 'images_generations', label: '图像生成 · /v1/images/generations' },
  { value: 'responses', label: '统一异步任务 · /v1/responses' },
  { value: 'audio_speech', label: '语音合成 · /v1/audio/speech' },
  { value: 'audio_transcriptions', label: '语音识别 · /v1/audio/transcriptions' },
  { value: 'rerank', label: '重排 · /v1/rerank' },
]

// 管理端先让用户按“能力”理解上游文档，再由系统确定实际平台入口。
// endpoint_type 仍是后端稳定字段，不能把它直接当作供应商的原始 URL。
const CAPABILITY_META = {
  chat_completions: { label: '对话生成', description: '文本对话与流式生成' },
  embeddings: { label: '向量生成', description: '文本向量化' },
  images_generations: { label: '图像生成', description: '同步图片生成' },
  responses: { label: '异步媒体任务', description: '提交任务后查询结果，适用于视频等异步能力' },
  audio_speech: { label: '语音合成', description: '文本转语音' },
  audio_transcriptions: { label: '语音识别', description: '音频转文字' },
  rerank: { label: '重排', description: '检索结果重排' },
}

const GENERIC_PROFILE_BY_ENDPOINT = {
  chat_completions: 'openai_chat',
  embeddings: 'openai_embedding',
  images_generations: 'openai_image',
  audio_speech: 'openai_tts',
  audio_transcriptions: 'openai_transcription',
  rerank: 'rerank_default',
}

// 每项都是已经实现、可复用的“平台请求 -> 上游请求/响应”的转换规则。
// 新模型优先复用这里的规则；只有上游动作、字段或异步生命周期不同，才需要新增。
const ADAPTER_PROFILE_META = {
  openai_chat: { endpointType: 'chat_completions', label: 'OpenAI 兼容 · 对话', hint: '适用于明确兼容 Chat Completions 的上游。' },
  openai_embedding: { endpointType: 'embeddings', label: 'OpenAI 兼容 · 向量', hint: '适用于明确兼容 Embeddings 的上游。' },
  openai_image: { endpointType: 'images_generations', label: 'OpenAI 兼容 · 图像生成', hint: '适用于明确兼容 Images API 的上游。' },
  openai_tts: { endpointType: 'audio_speech', label: 'OpenAI 兼容 · 语音合成', hint: '适用于明确兼容 Audio Speech 的上游。' },
  openai_transcription: { endpointType: 'audio_transcriptions', label: 'OpenAI 兼容 · 语音识别', hint: '适用于明确兼容 Audio Transcriptions 的上游。' },
  rerank_default: { endpointType: 'rerank', label: '通用 · 重排', hint: '适用于已验证的标准重排请求格式。' },
  responses_default: { endpointType: 'responses', label: '通用 Responses', hint: '仅当上游已支持通用 Responses 任务语义时可用。' },
  responses_media: { endpointType: 'responses', label: '通用异步媒体任务', hint: '适用于已实现的通用异步媒体任务转换。' },
  dmx_responses_image: { endpointType: 'responses', label: 'DMX · 异步图像任务', hint: '复用 DMX 已验证的异步图像请求转换。' },
  dmx_vidu_text2video: { endpointType: 'responses', label: 'DMX · Vidu 文生视频', hint: '复用 DMX 转发 Vidu 文生视频的已验证请求转换。' },
  vidu_text2video: { endpointType: 'responses', label: 'Vidu 原厂 · 文生视频', hint: '复用 Vidu 原厂文生视频的请求、轮询和结果解析。' },
  vidu_img2video: { endpointType: 'responses', label: 'Vidu 原厂 · 图生视频', hint: '复用 Vidu 原厂图生视频的请求、轮询和结果解析。' },
  vidu_text2image: { endpointType: 'responses', label: 'Vidu 原厂 · 文生图', hint: '复用 Vidu 原厂文生图的请求、轮询和结果解析。' },
  kling_text2image: { endpointType: 'responses', label: 'Kling 原厂 · 文生图', hint: '复用 Kling 原厂文生图的提交、轮询和结果解析。' },
}

export const supplierAdapterOptions = [
  { value: 'openai', label: 'OpenAI 兼容' },
  { value: 'anthropic', label: 'Anthropic 原生' },
  { value: 'gemini', label: 'Gemini 原生' },
  { value: 'vidu', label: 'Vidu 原生媒体' },
  { value: 'kling', label: 'Kling 原生图片' },
]

// SKU 表单只关心会影响规格和计费的字段；它不是完整的上游请求字段表。
// 其他未声明参数仍由对应供应商适配器处理/透传。
const SKU_SPECIFICATIONS = {
  vidu_text2video: {
    resolutionOptions: ['540p', '720p', '1080p'],
    duration: { min: 1, max: 16, step: 1, default: 5 },
    pricingMode: 'second',
    specificationHint: '清晰度为固定规格；用户只能调整时长，按秒计费。',
  },
  vidu_img2video: {
    resolutionOptions: ['540p', '720p', '1080p'],
    duration: { min: 1, max: 16, step: 1, default: 5 },
    pricingMode: 'second',
    specificationHint: '清晰度为固定规格；用户只能调整时长，按秒计费。',
  },
  vidu_text2image: {
    resolutionOptions: ['1080p', '2K', '4K'],
    pricingMode: 'request',
    specificationHint: '清晰度为固定规格；每个规格应单独建立 SKU 并按次计费。',
  },
  kling_text2image: {
    resolutionOptions: ['1k', '2k'],
    pricingMode: 'request',
    specificationHint: '清晰度为固定规格；每个规格应单独建立 SKU 并按次计费。',
  },
}

// 上游适配方式可以不同，但用户看到的模型调用规范必须稳定。这里只放已经
// 实测可完整承接的映射，不能把通用 Responses 误当成某个媒体模型的兼容渠道。
const PUBLIC_CONTRACT_BY_UPSTREAM_PROFILE = {
  dmx_vidu_text2video: 'vidu_text2video',
}

export function publicContractProfileForUpstreamAdapter(protocolProfile = '') {
  return PUBLIC_CONTRACT_BY_UPSTREAM_PROFILE[protocolProfile] || protocolProfile
}

export function protocolProfileLabel(protocolProfile = '') {
  return ADAPTER_PROFILE_META[protocolProfile]?.label || protocolProfile || '未配置'
}

export function capabilityLabel(endpointType = '') {
  return CAPABILITY_META[endpointType]?.label || endpointType || '未确定能力'
}

export function getCapabilityOptions(provider) {
  return getEndpointOptions(provider).map(({ value }) => ({
    value,
    label: capabilityLabel(value),
    desc: CAPABILITY_META[value]?.description || '',
  }))
}

export function endpointTypeForProtocolProfile(protocolProfile = '') {
  return ADAPTER_PROFILE_META[protocolProfile]?.endpointType || ''
}

export function publicContractLabel(protocolProfile = '') {
  const publicProfile = publicContractProfileForUpstreamAdapter(protocolProfile)
  return {
    openai_embedding: 'OpenAI 兼容向量',
    openai_image: 'OpenAI 兼容图像生成',
    dmx_responses_image: '异步图片任务',
    vidu_text2video: 'Vidu 文生视频',
    vidu_img2video: 'Vidu 图生视频',
    vidu_text2image: 'Vidu 文生图',
    kling_text2image: 'Kling 文生图',
  }[publicProfile] || (publicProfile ? '通用模型调用' : '尚未确定')
}

export function getSkuSpecification(protocolProfile = '') {
  return SKU_SPECIFICATIONS[publicContractProfileForUpstreamAdapter(protocolProfile)] || null
}

const OPENAI_COMPATIBLE_PROVIDERS = new Set([
  'openai', 'google', 'deepseek', 'siliconflow', 'zhipu', 'qwen',
  'moonshot', 'baichuan', 'minimax', 'yi', 'ollama', 'vllm', 'custom',
])

const endpointOptionsFor = (...values) =>
  universalEndpointOptions.filter(option => values.includes(option.value))

export function normalizeProviderAdapter(provider) {
  return OPENAI_COMPATIBLE_PROVIDERS.has(provider) ? 'openai' : provider || 'openai'
}

export function adapterLabel(provider) {
  const adapter = normalizeProviderAdapter(provider)
  return supplierAdapterOptions.find(option => option.value === adapter)?.label || provider || '未知适配器'
}

export function connectionTypeLabel(provider) {
  return adapterLabel(provider)
}

export function connectionTypeGuidance(provider = '') {
  const adapter = normalizeProviderAdapter(provider)
  if (adapter === 'vidu') return '当前选择：Vidu 原生媒体。仅用于直连 Vidu 官方 API；DMX 转发的 Vidu 模型仍选 OpenAI 兼容。'
  if (adapter === 'kling') return '当前选择：Kling 原生图片。仅用于直连 Kling 官方图片 API；聚合网关转发的 Kling 模型按网关协议选择。'
  if (adapter === 'anthropic') return '当前选择：Anthropic 原生。仅用于直连 Anthropic 官方 API；OpenAI 兼容中转选 OpenAI 兼容。'
  if (adapter === 'gemini') return '当前选择：Gemini 原生。仅用于直连 Gemini 官方 API；OpenAI 兼容中转选 OpenAI 兼容。'
  return '当前选择：OpenAI 兼容。适合 OpenAI 风格网关：OpenAI、DeepSeek、通义、硅基流动、DMX 等。'
}

/**
 * “自动同步”仅指通过 OpenAI 兼容的 /v1/models 发现模型列表。
 * 原生 API（例如 Vidu、Kling、Anthropic、Gemini）没有这条通用约定，
 * 不能把该开关误认为价格同步或万能模型同步。
 */
export function supportsModelAutoSync(provider, modelCatalogEnabled = true) {
  return modelCatalogEnabled !== false && normalizeProviderAdapter(provider) === 'openai'
}

export function getEndpointOptions(provider) {
  switch (normalizeProviderAdapter(provider)) {
    case 'anthropic':
      return endpointOptionsFor('chat_completions')
    case 'gemini':
      return endpointOptionsFor('chat_completions', 'embeddings', 'images_generations')
    case 'vidu':
      // Vidu 的文生图、文生视频、图生视频均通过平台统一异步入口提交并轮询。
      return endpointOptionsFor('responses')
    case 'kling':
      return endpointOptionsFor('responses')
    default:
      return universalEndpointOptions
  }
}

export function getProtocolProfileOptions(provider, endpointType) {
  const adapter = normalizeProviderAdapter(provider)
  if (adapter === 'dmxapi' && endpointType === 'responses') {
    return [
      { value: 'responses_default', label: '通用 Responses' },
      { value: 'dmx_responses_image', label: 'DMX · 异步图像任务' },
      { value: 'dmx_vidu_text2video', label: 'DMX · Vidu 文生视频' },
    ]
  }
  if (adapter === 'vidu' && endpointType === 'responses') {
    return [
      { value: 'vidu_text2video', label: 'Vidu 原厂 · 文生视频' },
      { value: 'vidu_img2video', label: 'Vidu 原厂 · 图生视频' },
      { value: 'vidu_text2image', label: 'Vidu 原厂 · 文生图' },
    ]
  }
  if (adapter === 'kling' && endpointType === 'responses') {
    return [{ value: 'kling_text2image', label: protocolProfileLabel('kling_text2image') }]
  }
  if (adapter === 'openai' || adapter === 'dmxapi') {
    const profile = GENERIC_PROFILE_BY_ENDPOINT[endpointType]
    return profile ? [{ value: profile, label: protocolProfileLabel(profile) }] : []
  }
  return []
}

export function getDefaultProtocolProfile(provider, endpointType, existingProfile = '') {
  if (existingProfile) return existingProfile
  return getProtocolProfileOptions(provider, endpointType)[0]?.value || ''
}

export function endpointLabel(value) {
  return universalEndpointOptions.find(option => option.value === value)?.label || value || '-'
}

export function platformEndpointPath(value) {
  return {
    chat_completions: '/v1/chat/completions',
    embeddings: '/v1/embeddings',
    images_generations: '/v1/images/generations',
    responses: '/v1/responses',
    audio_speech: '/v1/audio/speech',
    audio_transcriptions: '/v1/audio/transcriptions',
    rerank: '/v1/rerank',
  }[value] || '-'
}

export function adapterGuidance(provider, endpointType, protocolProfile = '') {
  const adapter = normalizeProviderAdapter(provider)
  const profile = ADAPTER_PROFILE_META[protocolProfile]
  if (profile) {
    if (profile.endpointType !== endpointType) {
      return {
        state: 'needs_adapter',
        title: '上游实现方式与平台能力不匹配',
        description: `“${profile.label}”只能用于${capabilityLabel(profile.endpointType)}，请更换平台能力或上游实现方式。`,
      }
    }
    return { state: 'ready', title: '可复用已有转换规则', description: profile.hint }
  }
  if (adapter === 'anthropic' || adapter === 'gemini') {
    return {
      state: 'ready',
      title: '使用供应商原生转换',
      description: '该供应商由已接入的原生适配器处理；请仍按其官方文档核实本能力可用。',
    }
  }
  return {
    state: 'needs_adapter',
    title: '需要新增上游转换规则',
    description: '当前没有可复用的请求转换规则。请先实现并验证该上游能力的请求、查询和结果解析，再添加 SKU。',
  }
}
