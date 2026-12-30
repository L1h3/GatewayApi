import { getSkuSpecification } from './adapter-profiles.js'

const CHANNEL_PRICING_MODES = new Set(['token', 'request', 'second'])

export function normalizeChannelPricingMode(model = {}) {
  const requested = String(model.pricing_mode || '').trim()
  if (CHANNEL_PRICING_MODES.has(requested)) return requested
  if (Number(model.price_per_second || 0) > 0) return 'second'
  if (Number(model.price_per_request || 0) > 0) return 'request'
  return 'token'
}

export function defaultChannelPricingMode(protocolProfile = '') {
  const specification = getSkuSpecification(protocolProfile)
  if (specification?.pricingMode) return specification.pricingMode
  if (['vidu_text2video', 'vidu_img2video'].includes(protocolProfile)) return 'second'
  if (['vidu_text2image', 'kling_text2image'].includes(protocolProfile)) return 'request'
  return 'token'
}

/**
 * 旧数据没有保存计费单位时，原生媒体档案可以提供安全的编辑建议。
 * 一旦存在非零成本，或已保存了非 Token 单位，则完全以保存值为准。
 */
export function editableChannelPricingMode(model = {}) {
  const savedMode = normalizeChannelPricingMode(model)
  const hasSavedCost = [
    model.input_price,
    model.output_price,
    model.cache_creation_price,
    model.cache_read_price,
    model.price_per_request,
    model.price_per_second,
  ].some(value => Number(value || 0) > 0)
  if (savedMode !== 'token' || hasSavedCost) return savedMode
  return defaultChannelPricingMode(model.protocol_profile)
}

export function channelCostLabel(model = {}) {
  const mode = normalizeChannelPricingMode(model)
  if (mode === 'request') return `¥${Number(model.price_per_request || 0).toFixed(4)}/次`
  if (mode === 'second') return `¥${Number(model.price_per_second || 0).toFixed(4)}/秒`
  const base = `输入 ¥${Number(model.input_price || 0).toFixed(4)}/1M · 输出 ¥${Number(model.output_price || 0).toFixed(4)}/1M`
  const cache = []
  if (Number(model.cache_creation_price || 0) > 0) cache.push(`写入 ¥${Number(model.cache_creation_price).toFixed(4)}/1M`)
  if (Number(model.cache_read_price || 0) > 0) cache.push(`命中 ¥${Number(model.cache_read_price).toFixed(4)}/1M`)
  return cache.length ? `${base} · ${cache.join(' · ')}` : base
}

/**
 * 发布模型的售价需要覆盖所有已选渠道，默认返回相同计费单位中的最高成本。
 * 返回的是显示/建议值，不会写回任何渠道模型。
 */
export function maxChannelCostReference(channels = [], pricingMode = 'token') {
  const mode = normalizeChannelPricingMode({ pricing_mode: pricingMode })
  const compatible = channels.filter(channel => normalizeChannelPricingMode(channel) === mode)
  if (!compatible.length) return { pricing_mode: mode }

  if (mode === 'request') {
    return {
      pricing_mode: mode,
      price_per_request: Math.max(...compatible.map(channel => Number(channel.price_per_request || 0))),
    }
  }
  if (mode === 'second') {
    return {
      pricing_mode: mode,
      price_per_second: Math.max(...compatible.map(channel => Number(channel.price_per_second || 0))),
    }
  }
  return {
    pricing_mode: mode,
    input_price: Math.max(...compatible.map(channel => Number(channel.input_price || 0))),
    output_price: Math.max(...compatible.map(channel => Number(channel.output_price || 0))),
    cache_creation_price: Math.max(...compatible.map(channel => Number(channel.cache_creation_price || 0))),
    cache_read_price: Math.max(...compatible.map(channel => Number(channel.cache_read_price || 0))),
  }
}
