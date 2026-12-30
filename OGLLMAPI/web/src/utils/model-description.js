import { modelVendorLabel } from './model-vendors.js'

const HAN_RE = /[\u3400-\u9fff]/

const CATEGORY_LABELS = {
  chat: { zh: '对话', en: 'chat' },
  embedding: { zh: '向量', en: 'embedding' },
  image: { zh: '图像生成', en: 'image generation' },
  video: { zh: '视频生成', en: 'video generation' },
  audio: { zh: '音频', en: 'audio' },
  rerank: { zh: '重排序', en: 'reranking' },
  tts: { zh: '语音合成', en: 'text-to-speech' },
  transcription: { zh: '语音识别', en: 'speech recognition' },
  transcribe: { zh: '语音识别', en: 'speech recognition' },
}

const CATEGORY_USE_CASES_EN = {
  chat: 'conversation, reasoning, coding, and content generation',
  embedding: 'semantic search, retrieval, clustering, and classification',
  image: 'image generation and visual content creation',
  video: 'video generation and creative media production',
  audio: 'audio processing workflows',
  rerank: 'search result reranking and relevance optimization',
  tts: 'speech synthesis workflows',
  transcription: 'speech-to-text and transcription workflows',
  transcribe: 'speech-to-text and transcription workflows',
}

const CATEGORY_USE_CASES_ZH = {
  chat: '对话、推理、代码和内容生成',
  embedding: '语义检索、向量召回、聚类和分类',
  image: '图像生成与视觉内容创作',
  video: '视频生成与创意媒体制作',
  audio: '音频处理工作流',
  rerank: '搜索结果重排序与相关性优化',
  tts: '语音合成工作流',
  transcription: '语音转写与识别工作流',
  transcribe: '语音转写与识别工作流',
}

function wantsEnglish(lang) {
  return String(lang || '').toLowerCase().startsWith('en')
}

function hasHan(value) {
  return HAN_RE.test(String(value || ''))
}

function modelName(model) {
  return String(model?.display_name || model?.model_name || 'This model').trim()
}

function providerName(model) {
  const vendor = modelVendorLabel(model, '')
  if (vendor) return vendor
  const provider = String(model?.provider || '').trim()
  return ['openai', 'dmxapi', 'custom', 'vidu', 'kling'].includes(provider.toLowerCase()) ? '' : provider
}

function categoryKey(model) {
  return String(model?.category || 'chat').toLowerCase()
}

function categoryLabel(model, lang) {
  const labels = CATEGORY_LABELS[categoryKey(model)]
  if (labels) return wantsEnglish(lang) ? labels.en : labels.zh
  return categoryKey(model) || (wantsEnglish(lang) ? 'model' : '模型')
}

function fallbackDescription(model, lang) {
  const name = modelName(model)
  const provider = providerName(model)
  const category = categoryLabel(model, lang)
  const key = categoryKey(model)

  if (wantsEnglish(lang)) {
    const providerPart = provider ? ` from ${provider}` : ''
    const useCase = CATEGORY_USE_CASES_EN[key] || 'AI tasks supported by this gateway'
    return `${name} is a ${category} model${providerPart}. Use it for ${useCase}.`
  }

  const providerPart = provider ? `由 ${provider} 提供的` : ''
  const useCase = CATEGORY_USE_CASES_ZH[key] || '本平台支持的 AI 任务'
  return `${name} 是${providerPart}${category}模型，适用于${useCase}。`
}

export function localizeModelDescription(model, lang, translate) {
  const raw = String(model?.description || '').trim()
  if (!raw) return wantsEnglish(lang) ? 'No model description available.' : '暂无模型说明'

  if (wantsEnglish(lang)) {
    const translated = String(translate ? translate(raw, 'en') : raw).trim()
    return hasHan(translated) ? fallbackDescription(model, 'en') : translated
  }

  return hasHan(raw) ? raw : fallbackDescription(model, 'zh')
}
