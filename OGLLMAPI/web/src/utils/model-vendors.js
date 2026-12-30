const MODEL_TEXT_FIELDS = [
  'model_id',
  'model_name',
  'display_name',
  'suggested_name',
  'normalized_name',
  'public_model_key',
  'published_as',
  'upstream_model',
  'channel_sku',
  'contract_profile',
  'protocol_profile',
]

const MODEL_ARRAY_FIELDS = ['variants', 'model_names']
const CHANNEL_ARRAY_FIELDS = ['channels', 'provider_channels', 'bindings']
const NATIVE_PROVIDER_VENDOR = new Map([
  ['vidu', 'vidu'],
  ['kling', 'kling'],
])

function normalize(value) {
  return String(value || '').trim().toLowerCase()
}

function pushCandidate(candidates, value) {
  const normalized = normalize(value)
  if (normalized) candidates.push(normalized)
}

function collectModelCandidates(input, candidates = []) {
  if (input == null) return candidates
  if (typeof input === 'string') {
    pushCandidate(candidates, input)
    return candidates
  }

  for (const field of MODEL_TEXT_FIELDS) {
    pushCandidate(candidates, input[field])
  }
  for (const field of MODEL_ARRAY_FIELDS) {
    if (Array.isArray(input[field])) {
      input[field].forEach(value => pushCandidate(candidates, value))
    }
  }
  for (const field of CHANNEL_ARRAY_FIELDS) {
    if (Array.isArray(input[field])) {
      input[field].forEach(channel => collectModelCandidates(channel, candidates))
    }
  }
  return candidates
}

function explicitNativeProviderVendor(input) {
  if (!input || typeof input === 'string') return ''
  const providers = []
  pushCandidate(providers, input.provider)
  pushCandidate(providers, input.channel_provider)
  if (Array.isArray(input.providers)) input.providers.forEach(provider => pushCandidate(providers, provider))
  for (const field of CHANNEL_ARRAY_FIELDS) {
    if (!Array.isArray(input[field])) continue
    for (const channel of input[field]) {
      pushCandidate(providers, channel?.provider)
      pushCandidate(providers, channel?.channel_provider)
    }
  }
  for (const provider of providers) {
    const vendor = NATIVE_PROVIDER_VENDOR.get(provider)
    if (vendor) return vendor
  }
  return ''
}

export const modelVendorRules = [
  { key: 'anthropic', label: 'Anthropic', match: n => /^claude(?:[-/_]|\d|$)/.test(n) || /^anthropic[-/_]/.test(n) },
  { key: 'openai', label: 'OpenAI', match: n => /^(gpt(?:[-/_]|\d|$)|chatgpt|o[1345](?:[-/_]|$)|dall-e|whisper|tts[-/_]|text-(?:embedding|moderation)|omni-moderation|codex[-/_])/.test(n) },
  { key: 'google', label: 'Google', match: n => /^(gemini[-/_]|gemma[-/_])/.test(n) },
  { key: 'deepseek', label: 'DeepSeek', match: n => /^deepseek[-/_]/.test(n) },
  { key: 'alibaba', label: '阿里云 / Qwen', match: n => /^(qwen(?:[-/_]|\d|$)|qwq|wan(?:[-/_]|[\d.])|wanx[-/_]|tongyi[-/_])/.test(n) },
  { key: 'kling', label: 'Kling', match: n => /^(kling(?:[-/_]|\d|$)|kwai[-/_]?kling|kwaivgi[-/_]?kling)/.test(n) },
  { key: 'vidu', label: 'Vidu', match: n => /^(vidu(?:[-/_]|\d|q|$)|viduq\d|dmx[-/_]?vidu)/.test(n) },
  { key: 'baai', label: 'BAAI', match: n => /^(bge(?:[-/_]|$)|baai[-/_])/.test(n) },
  { key: 'bytedance', label: '字节豆包', match: n => /^doubao[-/_]/.test(n) },
  { key: 'zhipu', label: '智谱AI', match: n => /^(glm[-/_]|chatglm)/.test(n) },
  { key: 'minimax', label: 'MiniMax', match: n => /^(minimax|abab[-/_])/.test(n) },
  { key: 'moonshot', label: 'Kimi', match: n => /^(moonshot|kimi)[-/_]/.test(n) },
  { key: 'yi', label: '零一万物', match: n => /^yi[-/_]/.test(n) },
  { key: 'baichuan', label: '百川智能', match: n => /^baichuan[-/_]/.test(n) },
  { key: 'tencent', label: '腾讯', match: n => /^hunyuan[-/_]/.test(n) },
  { key: 'baidu', label: '百度', match: n => /^ernie[-/_]/.test(n) },
  { key: 'iflytek', label: '科大讯飞', match: n => /^spark[-/_]/.test(n) },
  { key: 'midjourney', label: 'Midjourney', match: n => /^(mj[-/_]|midjourney)/.test(n) },
  { key: 'stability', label: 'Stability AI', match: n => /^(stable[-/_]|sd[-/_]|sdxl)/.test(n) },
  { key: 'bfl', label: 'Black Forest', match: n => /^flux[-/_]/.test(n) },
  { key: 'meta', label: 'Meta', match: n => /^(llama|meta[-/_]llama)/.test(n) },
  { key: 'mistral', label: 'Mistral AI', match: n => /^(mistral|mixtral|codestral|pixtral)/.test(n) },
  { key: 'cohere', label: 'Cohere', match: n => /^(command[-/_]|embed[-/_]|rerank[-/_])/.test(n) },
  { key: 'jina', label: 'Jina AI', match: n => /^jina[-/_]/.test(n) },
  { key: 'microsoft', label: 'Microsoft', match: n => /^phi[-/_]/.test(n) },
  { key: 'xai', label: 'xAI', match: n => /^grok[-/_]/.test(n) },
  { key: 'suno', label: 'Suno', match: n => /^suno[-/_]/.test(n) },
]

export function getModelVendor(input) {
  const candidates = collectModelCandidates(input)
  for (const rule of modelVendorRules) {
    if (candidates.some(candidate => rule.match(candidate))) return rule.key
  }
  return explicitNativeProviderVendor(input) || 'other'
}

export function modelVendorLabel(input, fallback = '其他') {
  const key = getModelVendor(input)
  return modelVendorRules.find(rule => rule.key === key)?.label || fallback
}

export function buildModelVendorTabs(items, includeItem = () => true) {
  const counts = {}
  for (const item of items || []) {
    if (!includeItem(item)) continue
    const key = getModelVendor(item)
    counts[key] = (counts[key] || 0) + 1
  }

  const tabs = []
  for (const rule of modelVendorRules) {
    if (counts[rule.key]) tabs.push({ key: rule.key, label: rule.label, count: counts[rule.key] })
  }
  if (counts.other) tabs.push({ key: 'other', label: '其他', count: counts.other })
  return tabs
}
