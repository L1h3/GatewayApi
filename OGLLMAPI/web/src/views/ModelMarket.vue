<template>
  <div class="model-market">
    <div class="page-header">
      <div>
        <h2>模型市场</h2>
        <p class="page-desc">浏览已发布模型，查看类型与对外售价</p>
      </div>
    </div>

    <!-- Filters -->
    <div class="market-filters">
      <div class="filter-row">
        <div class="search-wrap">
          <el-input
            v-model="searchText"
            placeholder="搜索模型名称..."
            :prefix-icon="Search"
            clearable
            size="small"
          />
        </div>
        <div class="filter-tags">
          <span
            v-for="cat in categories"
            :key="cat.value"
            :class="['pill-tag', { active: activeCategory === cat.value }]"
            @click="activeCategory = cat.value"
          >{{ cat.label }}</span>
        </div>
        <label v-if="unavailableCount > 0" class="show-unavailable">
          <input type="checkbox" v-model="showUnavailable" />
          显示不可用 ({{ unavailableCount }})
        </label>
      </div>
      <!-- Vendor filter row -->
      <div class="filter-row" v-if="vendorTabs.length > 1">
        <div class="filter-tags">
          <span :class="['pill-tag', 'vendor-pill', { active: !activeVendor }]" @click="activeVendor = ''">全部厂家</span>
          <span
            v-for="v in vendorTabs" :key="v.key"
            :class="['pill-tag', 'vendor-pill', { active: activeVendor === v.key }]"
            @click="activeVendor = activeVendor === v.key ? '' : v.key"
          >{{ v.label }}<em class="vendor-cnt">{{ v.count }}</em></span>
        </div>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="loading-wrap">
      <el-skeleton :rows="6" animated />
    </div>

    <!-- Model Cards Grid -->
    <div v-else-if="filteredModels.length" class="model-grid">
      <el-tooltip
        v-for="model in filteredModels"
        :key="model.model_name"
        :disabled="!modelUnavailableTooltip(model)"
        :content="modelUnavailableTooltip(model)"
        placement="top-start"
        :show-after="160"
        effect="light"
        popper-class="market-error-tooltip"
      >
        <div
          class="model-card"
          :class="{
            'card-unavailable': isModelUnavailable(model),
            'model-card-hot': model.is_hot && !isModelUnavailable(model),
          }"
        >
          <div class="card-top">
            <div class="card-title-row">
              <span class="status-indicator" :class="isModelUnavailable(model) ? 'offline' : 'online'" />
              <el-tooltip
                :content="model.model_name"
                placement="top-start"
                :show-after="220"
                effect="light"
                popper-class="model-name-tooltip"
              >
                <span class="model-name" :title="model.model_name">{{ model.model_name }}</span>
              </el-tooltip>
              <span v-if="isModelUnavailable(model)" class="unavailable-badge">不可用</span>
            </div>
            <div class="card-top-badges">
              <span v-if="model.is_hot && !isModelUnavailable(model)" class="hot-card-badge">
                <span class="hot-card-badge-mark">HOT</span>
                <span>热门</span>
              </span>
              <span class="provider-pill">{{ modelVendorLabel(model) }}</span>
            </div>
          </div>

          <div class="card-caps">
            <span class="cap-pill cap-pill-type">{{ model.type_label || categoryLabel(model.category) }}</span>
            <span v-if="model.is_hot" class="cap-pill cap-pill-hot">
              <span class="hot-pulse-dot"></span>
              <span>火热</span>
            </span>
            <span v-if="cardDiscountText(model)" class="cap-pill cap-pill-discount">{{ cardDiscountText(model) }}</span>
            <span v-if="marketLimitedSaleText(model)" class="cap-pill cap-pill-sale" :class="model.limited_sale_status">
              <span class="sale-pulse-dot"></span>
              <span>{{ marketLimitedSaleText(model) }}</span>
            </span>
          </div>

          <div v-if="!isModelUnavailable(model) && model.tested_at" class="availability-meta">
            最近检测：{{ formatTestedAt(model.tested_at) }}
          </div>
          <div v-else class="availability-meta availability-meta-placeholder" aria-hidden="true">
            <span>占位</span>
          </div>

          <div class="card-pricing">
            <template v-if="model.pricing_mode === 'request'">
              <div class="price-block price-block-full">
                <span class="price-block-title">按次价格（¥/次）</span>
                <div class="price-metric">
                  <span class="price-metric-label">平台售价</span>
                  <span class="price-value-row">
                    <span :class="['price-val', platformPriceClass(model, 'request')]">{{ platformPriceText(model, 'request') }}</span>
                    <span v-if="priceDiscountText(model, 'request')" class="price-discount-badge">{{ priceDiscountText(model, 'request') }}</span>
                  </span>
                  <span v-if="postSalePriceText(model, 'request')" class="post-sale-price-row">
                    <span>活动后</span>
                    <span class="post-sale-price-val">{{ postSalePriceText(model, 'request') }}</span>
                    <span v-if="postSaleDiscountText(model, 'request')" class="post-sale-discount-badge">{{ postSaleDiscountText(model, 'request') }}</span>
                  </span>
                </div>
                <div v-if="requestCapText(model)" class="price-metric">
                  <span class="price-metric-label">官方价格</span>
                  <span class="price-val price-val-cap">{{ requestCapText(model) }}</span>
                </div>
              </div>
            </template>
            <template v-else-if="model.pricing_mode === 'second'">
              <div class="price-block price-block-full">
                <span class="price-block-title">按秒价格（¥/秒）</span>
                <div class="price-metric">
                  <span class="price-metric-label">平台售价</span>
                  <span class="price-value-row">
                    <span :class="['price-val', platformPriceClass(model, 'second')]">{{ platformPriceText(model, 'second') }}</span>
                    <span v-if="priceDiscountText(model, 'second')" class="price-discount-badge">{{ priceDiscountText(model, 'second') }}</span>
                  </span>
                  <span v-if="postSalePriceText(model, 'second')" class="post-sale-price-row">
                    <span>活动后</span>
                    <span class="post-sale-price-val">{{ postSalePriceText(model, 'second') }}</span>
                    <span v-if="postSaleDiscountText(model, 'second')" class="post-sale-discount-badge">{{ postSaleDiscountText(model, 'second') }}</span>
                  </span>
                </div>
                <div v-if="secondCapText(model)" class="price-metric">
                  <span class="price-metric-label">官方价格</span>
                  <span class="price-val price-val-cap">{{ secondCapText(model) }}</span>
                </div>
              </div>
            </template>
            <template v-else>
              <div class="price-block">
                <span class="price-block-title">输入价格（¥/1M tokens）</span>
                <div class="price-metric">
                  <span class="price-metric-label">平台售价</span>
                  <span class="price-value-row">
                    <span :class="['price-val', platformPriceClass(model, 'input')]">{{ platformPriceText(model, 'input') }}</span>
                    <span v-if="priceDiscountText(model, 'input')" class="price-discount-badge">{{ priceDiscountText(model, 'input') }}</span>
                  </span>
                  <span v-if="postSalePriceText(model, 'input')" class="post-sale-price-row">
                    <span>活动后</span>
                    <span class="post-sale-price-val">{{ postSalePriceText(model, 'input') }}</span>
                    <span v-if="postSaleDiscountText(model, 'input')" class="post-sale-discount-badge">{{ postSaleDiscountText(model, 'input') }}</span>
                  </span>
                </div>
                <div v-if="tokenCapInputText(model)" class="price-metric">
                  <span class="price-metric-label">官方价格</span>
                  <span class="price-val price-val-cap">{{ tokenCapInputText(model) }}</span>
                </div>
              </div>
              <div class="price-block">
                <span class="price-block-title">输出价格（¥/1M tokens）</span>
                <div class="price-metric">
                  <span class="price-metric-label">平台售价</span>
                  <span class="price-value-row">
                    <span :class="['price-val', platformPriceClass(model, 'output')]">{{ platformPriceText(model, 'output') }}</span>
                    <span v-if="priceDiscountText(model, 'output')" class="price-discount-badge">{{ priceDiscountText(model, 'output') }}</span>
                  </span>
                  <span v-if="postSalePriceText(model, 'output')" class="post-sale-price-row">
                    <span>活动后</span>
                    <span class="post-sale-price-val">{{ postSalePriceText(model, 'output') }}</span>
                    <span v-if="postSaleDiscountText(model, 'output')" class="post-sale-discount-badge">{{ postSaleDiscountText(model, 'output') }}</span>
                  </span>
                </div>
                <div v-if="tokenCapOutputText(model)" class="price-metric">
                  <span class="price-metric-label">官方价格</span>
                  <span class="price-val price-val-cap">{{ tokenCapOutputText(model) }}</span>
                </div>
              </div>
            </template>
          </div>

          <div class="card-bottom">
            <button
              class="intro-btn"
              @click="showDescription(model)"
            >模型说明</button>
            <div class="card-actions">
              <button
                class="docs-btn"
                @click="openDocs(model)"
                title="查看该模型接入文档"
              >文档</button>
              <button
                v-if="userStore.isSuperAdmin && isModelUnavailable(model)"
                class="recheck-btn"
                :disabled="!!model._rechecking"
                @click="recheckModel(model)"
              >{{ model._rechecking ? '检测中...' : '重新检测' }}</button>
              <button
                v-if="!['transcription', 'transcribe'].includes(model.category)"
                class="try-btn"
                @click="tryModel(model)"
                :disabled="isModelUnavailable(model)"
                :title="isModelUnavailable(model) ? '模型当前不可用' : '前往测试广场试用'"
              >试用</button>
            </div>
          </div>
        </div>
      </el-tooltip>
    </div>

    <!-- Empty State -->
    <div v-else class="empty-state">
      <div class="empty-text">没有匹配的模型</div>
      <el-button size="small" @click="resetFilters" style="margin-top:12px">重置筛选</el-button>
    </div>

    <el-dialog v-model="descriptionVisible" :title="descriptionDialogTitle" width="560px" destroy-on-close>
      <div class="description-dialog-content">{{ descriptionDialogText }}</div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getModelMarketplace, testModelProviders } from '../api'
import { tt } from '../i18n/runtime'
import { useUserStore } from '../stores/user'
import { parseServerDateTime } from '../utils/datetime'
import { localizeModelDescription } from '../utils/model-description'
import { subscribeModelMarketStatusChanged } from '../utils/model-market-sync'
import { buildModelVendorTabs, getModelVendor, modelVendorLabel } from '../utils/model-vendors'

const router = useRouter()
const { locale } = useI18n()
const userStore = useUserStore()
const loading = ref(false)
const models = ref([])
const searchText = ref('')
const activeCategory = ref('')
const activeVendor = ref('')
const showUnavailable = ref(true)
const descriptionVisible = ref(false)
const descriptionTarget = ref(null)
const countdownNow = ref(Date.now())
let marketSyncDispose = null
let marketReloadTimer = null
let marketClockTimer = null
let lastLimitedSaleBoundaryReloadAt = 0

const COSTLY_RECHECK_CATEGORIES = new Set(['image', 'video'])
const COSTLY_RECHECK_PROFILES = new Set([
  'responses_media',
  'dmx_responses_image',
  'dmx_vidu_text2video',
  'vidu_text2video',
  'vidu_img2video',
  'vidu_text2image',
  'kling_text2image',
])

function isModelUnavailable(model) {
  return model?.status === 'unavailable' || model?.test_status === 'failed'
}

const unavailableCount = computed(() => models.value.filter(isModelUnavailable).length)
const descriptionDialogTitle = computed(() => {
  const model = descriptionTarget.value
  const title = tt('模型说明', undefined, locale.value)
  return model ? `${model.display_name || model.model_name} · ${title}` : title
})
const descriptionDialogText = computed(() => localizeModelDescription(
  descriptionTarget.value,
  locale.value,
  (value, lang) => tt(value, undefined, lang),
))

const knownCategoryLabels = { chat: '对话', embedding: '向量', image: '图像', video: '视频', audio: '音频', rerank: '重排序', tts: '语音合成', transcription: '语音识别' }
const HIDDEN_CATEGORIES = new Set(['transcribe', 'transcription'])

const categories = computed(() => {
  const tabs = [{ value: '', label: '全部' }]
  const seen = new Set()
  for (const m of models.value) {
    const cat = m.category || 'chat'
    if (!seen.has(cat) && !HIDDEN_CATEGORIES.has(cat)) {
      seen.add(cat)
      tabs.push({ value: cat, label: knownCategoryLabels[cat] || cat })
    }
  }
  return tabs
})

const vendorTabs = computed(() => {
  return buildModelVendorTabs(models.value, m => !HIDDEN_CATEGORIES.has(m.category))
})

const filteredModels = computed(() => {
  return models.value.filter(m => {
    if (HIDDEN_CATEGORIES.has(m.category)) return false
    if (!showUnavailable.value && isModelUnavailable(m)) return false
    if (activeCategory.value && m.category !== activeCategory.value) return false
    if (activeVendor.value && getModelVendor(m) !== activeVendor.value) return false
    if (searchText.value) {
      const q = searchText.value.trim().toLowerCase()
      const haystack = [
        m.model_name,
        m.display_name,
        modelVendorLabel(m),
        categoryLabel(m.category),
      ].join(' ').toLowerCase()
      if (!haystack.includes(q)) return false
    }
    return true
  }).sort((a, b) => {
    const hotRank = Number(Boolean(b.is_hot && !isModelUnavailable(b))) - Number(Boolean(a.is_hot && !isModelUnavailable(a)))
    if (hotRank !== 0) return hotRank
    return String(a.model_name || '').localeCompare(String(b.model_name || ''))
  })
})

function formatPrice(price) {
  if (price === 0) return '0'
  if (price < 0.0001) return price.toExponential(1)
  if (price < 0.01) return price.toFixed(4)
  return price.toFixed(3)
}

function categoryLabel(category) {
  return knownCategoryLabels[category] || category || '模型'
}

function requestCapText(model) {
  const value = model.cap_per_request ?? model.price_cap_request
  return value > 0 ? `¥${formatPrice(value)}` : ''
}

function modelUnavailableTooltip(model) {
  if (!isModelUnavailable(model)) return ''
  return normalizeAvailabilityReason(modelUnavailableRawReason(model))
}

function modelUnavailableRawReason(model) {
  return (model?.test_error || '').trim() || '当前模型或其绑定供应商不可用'
}

function normalizeAvailabilityReason(reason) {
  const text = String(reason || '').replace(/\s+/g, ' ').trim()
  if (!text) return '当前模型或其绑定供应商不可用'

  const statusMatch = text.match(/(?:Client|Server) error '(\d{3})\s+([^']+)'/i)
    || text.match(/\bHTTP\s+(\d{3})(?:\s+([^:，,]+))?/i)
  if (statusMatch) {
    const code = statusMatch[1]
    const phrase = (statusMatch[2] || '').trim()
    if (code === '400') return `HTTP ${code}${phrase ? ` ${phrase}` : ''}，上游拒绝了检测请求`
    if (code === '401' || code === '403') return `HTTP ${code}${phrase ? ` ${phrase}` : ''}，上游鉴权未通过`
    if (code === '404') return `HTTP ${code}${phrase ? ` ${phrase}` : ''}，目标模型或供应商不存在`
    if (code === '405') return `HTTP ${code}${phrase ? ` ${phrase}` : ''}，上游接口暂不支持当前检测方式`
    if (code === '429') return `HTTP ${code}${phrase ? ` ${phrase}` : ''}，上游触发了限流`
    if (code.startsWith('5')) return `HTTP ${code}${phrase ? ` ${phrase}` : ''}，上游服务暂时异常`
    return `HTTP ${code}${phrase ? ` ${phrase}` : ''}`
  }

  return text
    .replace(/For more information check:\s*\S+/i, '')
    .replace(/for url\s*'[^']*'/i, '')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/[：:]\s*$/g, '')
    .trim() || '当前模型或其绑定供应商不可用'
}

function formatTestedAt(value) {
  if (!value) return ''
  const date = parseServerDateTime(value)
  if (!date) return value
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function parseLimitedSaleDateTime(value) {
  if (!value) return null
  if (value instanceof Date) return value
  const raw = String(value).trim()
  if (!raw) return null
  const normalized = raw.includes('T') ? raw : raw.replace(' ', 'T')
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? null : date
}

function formatLimitedSaleTime(value, withYear = false) {
  if (!value) return ''
  const date = parseLimitedSaleDateTime(value)
  if (!date) return value
  const options = withYear
    ? { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }
    : { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }
  return date.toLocaleString('zh-CN', options)
}

function formatCountdown(target) {
  const date = parseLimitedSaleDateTime(target)
  if (!date) return ''
  let diff = date.getTime() - countdownNow.value
  if (diff <= 0) return ''
  const days = Math.floor(diff / 86_400_000)
  diff -= days * 86_400_000
  const hours = Math.floor(diff / 3_600_000)
  diff -= hours * 3_600_000
  const minutes = Math.floor(diff / 60_000)
  diff -= minutes * 60_000
  const seconds = Math.floor(diff / 1000)
  const pad = n => String(n).padStart(2, '0')
  if (days > 0) return `${days}天 ${pad(hours)}:${pad(minutes)}:${pad(seconds)}`
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}`
}

function marketLimitedSaleText(model) {
  const status = limitedSaleDisplayStatus(model)
  if (status === 'active') {
    const countdown = formatCountdown(model.limited_sale_ends_at)
    return countdown ? `活动价剩 ${countdown}` : `活动价至 ${formatLimitedSaleTime(model.limited_sale_ends_at)}`
  }
  if (status === 'scheduled') {
    const countdown = formatCountdown(model.limited_sale_starts_at)
    return countdown ? `距活动价 ${countdown}` : `活动价 ${formatLimitedSaleTime(model.limited_sale_starts_at)} 开始`
  }
  return ''
}

function secondCapText(model) {
  const value = model.cap_per_second
  return value > 0 ? `¥${formatPrice(value)}` : ''
}

function tokenCapInputText(model) {
  const value = model.cap_input_cny ?? model.cap_input ?? model.price_cap_input
  if (!(value > 0)) return ''
  const pricePerMillion = model.cap_input_cny != null ? value * 1000 : value * 1000
  return `¥${formatPrice(pricePerMillion)}`
}

function tokenCapOutputText(model) {
  const value = model.cap_output_cny ?? model.cap_output ?? model.price_cap_output
  if (!(value > 0)) return ''
  const pricePerMillion = model.cap_output_cny != null ? value * 1000 : value * 1000
  return `¥${formatPrice(pricePerMillion)}`
}

function platformPriceClass(model, kind) {
  return isDiscountedPrice(model, kind) ? 'price-val-discount' : ''
}

function toFiniteNumber(value, fallback = 0) {
  if (value === null || value === undefined || value === '') return fallback
  const number = Number(value)
  return Number.isFinite(number) ? number : fallback
}

function hasActiveLimitedSaleFlag(model) {
  return model?.limited_sale_status === 'active' || Boolean(model?.limited_sale_active)
}

function limitedSaleDisplayStatus(model) {
  const status = model?.limited_sale_status
  const now = countdownNow.value

  if (hasActiveLimitedSaleFlag(model)) {
    const endsAt = parseLimitedSaleDateTime(model.limited_sale_ends_at)
    return endsAt && endsAt.getTime() <= now ? 'expired' : 'active'
  }
  if (status === 'scheduled') {
    const startsAt = parseLimitedSaleDateTime(model.limited_sale_starts_at)
    return startsAt && startsAt.getTime() <= now ? 'pending_refresh' : 'scheduled'
  }
  return status || 'disabled'
}

function isLimitedSaleActive(model) {
  return limitedSaleDisplayStatus(model) === 'active'
}

function getPlatformPrice(model, kind, mode = 'current') {
  const normal = mode === 'normal'
  if (!normal && limitedSaleDisplayStatus(model) === 'expired') {
    return getPlatformPrice(model, kind, 'normal')
  }

  if (kind === 'request') {
    return normal
      ? toFiniteNumber(model.normal_price_per_request, toFiniteNumber(model.price_per_request))
      : toFiniteNumber(model.price_per_request)
  }
  if (kind === 'second') {
    return normal
      ? toFiniteNumber(model.normal_price_per_second, toFiniteNumber(model.price_per_second))
      : toFiniteNumber(model.price_per_second)
  }
  if (kind === 'input') {
    return normal
      ? toFiniteNumber(model.normal_input_price_cny, toFiniteNumber(model.input_price_cny)) * 1000
      : toFiniteNumber(model.input_price_cny) * 1000
  }
  if (kind === 'output') {
    return normal
      ? toFiniteNumber(model.normal_output_price_cny, toFiniteNumber(model.output_price_cny)) * 1000
      : toFiniteNumber(model.output_price_cny) * 1000
  }

  return 0
}

function platformPriceText(model, kind) {
  return `¥${formatPrice(getPlatformPrice(model, kind))}`
}

function getOfficialPrice(model, kind) {
  if (kind === 'request') return toFiniteNumber(model.cap_per_request ?? model.price_cap_request)
  if (kind === 'second') return toFiniteNumber(model.cap_per_second)
  if (kind === 'input') return toFiniteNumber(model.cap_input_cny ?? model.cap_input ?? model.price_cap_input) * 1000
  if (kind === 'output') return toFiniteNumber(model.cap_output_cny ?? model.cap_output ?? model.price_cap_output) * 1000
  return 0
}

function getPricePair(model, kind) {
  return {
    platform: getPlatformPrice(model, kind),
    official: getOfficialPrice(model, kind),
  }
}

function isDiscountedPrice(model, kind) {
  const { platform, official } = getPricePair(model, kind)
  return platform >= 0 && official > 0 && platform < official
}

function formatDiscountLabel(platform, official) {
  if (!(platform >= 0) || !(official > 0) || platform >= official) return ''
  if (platform === 0) return '免费'

  const fold = (platform / official) * 10
  const decimals = fold >= 9.5 ? 2 : 1
  const factor = 10 ** decimals
  const roundedDown = Math.floor(fold * factor) / factor
  return `${roundedDown.toFixed(decimals).replace(/\.0+$/, '').replace(/(\.\d)0$/, '$1')}折`
}

function priceDiscountText(model, kind) {
  const { platform, official } = getPricePair(model, kind)
  return formatDiscountLabel(platform, official)
}

function getPostSalePricePair(model, kind) {
  return {
    current: getPlatformPrice(model, kind),
    normal: getPlatformPrice(model, kind, 'normal'),
    official: getOfficialPrice(model, kind),
  }
}

function postSalePriceText(model, kind) {
  if (!isLimitedSaleActive(model)) return ''
  const { current, normal } = getPostSalePricePair(model, kind)
  if (!(normal > current)) return ''
  return `¥${formatPrice(normal)}`
}

function postSaleDiscountText(model, kind) {
  if (!isLimitedSaleActive(model)) return ''
  const { current, normal, official } = getPostSalePricePair(model, kind)
  if (!(normal > current)) return ''
  return formatDiscountLabel(normal, official)
}

function cardDiscountText(model) {
  const kinds = model?.pricing_mode === 'request'
    ? ['request']
    : model?.pricing_mode === 'second'
      ? ['second']
      : ['input', 'output']

  const best = kinds
    .map(kind => getPricePair(model, kind))
    .filter(({ platform, official }) => platform >= 0 && official > 0 && platform < official)
    .sort((a, b) => (a.platform / a.official) - (b.platform / b.official))[0]

  if (!best) return ''
  const label = formatDiscountLabel(best.platform, best.official)
  return label === '免费' ? '免费价' : `低至${label}`
}

function tryModel(model) {
  router.push({ path: '/playground', query: { model: model.model_name } })
}

function openDocs(model) {
  router.push({ path: '/docs', query: { model: model.model_name } })
}

function isCostlyMediaRecheck(model) {
  const category = String(model?.category || '').toLowerCase()
  const profile = String(model?.contract_profile || model?.protocol_profile || '').toLowerCase()
  const endpoint = String(model?.endpoint_type || '').toLowerCase()
  return COSTLY_RECHECK_CATEGORIES.has(category)
    || COSTLY_RECHECK_PROFILES.has(profile)
    || (endpoint === 'responses' && (
      profile.includes('media')
      || profile.includes('image')
      || profile.includes('video')
      || profile.includes('vidu')
      || profile.includes('kling')
    ))
}

async function confirmCostlyMediaRecheck(model) {
  if (!isCostlyMediaRecheck(model)) return true
  const name = model?.display_name || model?.model_name || '当前模型'
  try {
    await ElMessageBox.confirm(
      `将对「${name}」发起真实上游探测。图片、视频、Responses 媒体模型会消耗上游渠道额度/余额，或产生供应商费用；不会扣本平台用户/组织余额。是否继续？`,
      '确认重新检测',
      {
        type: 'warning',
        confirmButtonText: '继续检测',
        cancelButtonText: '取消',
        closeOnClickModal: false,
      },
    )
    return true
  } catch {
    return false
  }
}

async function recheckModel(model) {
  if (model?._rechecking) return
  const shouldContinue = await confirmCostlyMediaRecheck(model)
  if (!shouldContinue) return
  model._rechecking = true
  try {
    const res = await testModelProviders(model.model_name)
    const ok = Number(res?.available || 0)
    model.test_status = res?.test_status || model.test_status
    if (model.test_status === 'ok') {
      model.status = 'available'
    }
    ElMessage[ok > 0 ? 'success' : 'warning'](
      ok > 0 ? `${model.model_name} 检测通过` : `${model.model_name} 当前检测未通过`
    )
    await loadModels()
  } finally {
    model._rechecking = false
  }
}

function showDescription(model) {
  descriptionTarget.value = model
  descriptionVisible.value = true
}

function resetFilters() {
  searchText.value = ''
  activeCategory.value = ''
  activeVendor.value = ''
  showUnavailable.value = true
}

async function loadModels(options = {}) {
  const { silent = false } = options
  if (!silent) loading.value = true
  try {
    models.value = await getModelMarketplace()
  } catch (e) {
    if (!silent) {
      ElMessage.error('加载模型列表失败')
    } else {
      console.warn('ModelMarket background refresh failed:', e)
    }
  } finally {
    if (!silent) loading.value = false
  }
}

function scheduleModelReload(delay = 0) {
  if (marketReloadTimer) window.clearTimeout(marketReloadTimer)
  marketReloadTimer = window.setTimeout(() => {
    marketReloadTimer = null
    void loadModels({ silent: true })
  }, delay)
}

function syncLimitedSaleBoundary() {
  const now = Date.now()
  if (now - lastLimitedSaleBoundaryReloadAt < 3000) return
  const shouldReload = models.value.some(model => {
    if (hasActiveLimitedSaleFlag(model)) {
      const endsAt = parseLimitedSaleDateTime(model.limited_sale_ends_at)
      return endsAt && endsAt.getTime() <= now
    }
    if (model?.limited_sale_status === 'scheduled') {
      const startsAt = parseLimitedSaleDateTime(model.limited_sale_starts_at)
      return startsAt && startsAt.getTime() <= now
    }
    return false
  })
  if (!shouldReload) return
  lastLimitedSaleBoundaryReloadAt = now
  scheduleModelReload(0)
}

function handleVisibilitySync() {
  if (typeof document !== 'undefined' && document.visibilityState !== 'visible') return
  scheduleModelReload(0)
}

onMounted(() => {
  void loadModels()
  marketClockTimer = window.setInterval(() => {
    countdownNow.value = Date.now()
    syncLimitedSaleBoundary()
  }, 1000)
  marketSyncDispose = subscribeModelMarketStatusChanged(() => {
    scheduleModelReload(120)
  })
  document.addEventListener('visibilitychange', handleVisibilitySync)
  window.addEventListener('focus', handleVisibilitySync)
})

onBeforeUnmount(() => {
  if (marketReloadTimer) {
    window.clearTimeout(marketReloadTimer)
    marketReloadTimer = null
  }
  if (marketSyncDispose) {
    marketSyncDispose()
    marketSyncDispose = null
  }
  if (marketClockTimer) {
    window.clearInterval(marketClockTimer)
    marketClockTimer = null
  }
  document.removeEventListener('visibilitychange', handleVisibilitySync)
  window.removeEventListener('focus', handleVisibilitySync)
})
</script>

<style scoped>
.model-market { width: 100%; }

/* Filters */
.market-filters { margin-bottom: 16px; }
.filter-row { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; flex-wrap: wrap; }
.search-wrap { width: 240px; flex-shrink: 0; }
.search-wrap :deep(.el-input__wrapper) { background: #fff; box-shadow: 0 0 0 1px var(--color-border) inset; border-radius: 6px; height: 32px; }
.search-wrap :deep(.el-input__inner) { height: 32px; }
.search-wrap :deep(.el-input__wrapper:hover) { box-shadow: 0 0 0 1px var(--color-border-hover) inset; }
.search-wrap :deep(.el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px var(--color-primary) inset; }
.search-wrap :deep(.el-input__inner) { color: var(--color-text-primary); font-size: 13px; }
.search-wrap :deep(.el-input__inner::placeholder) { color: var(--color-text-muted); }
.filter-label { font-size: 11px; font-weight: 500; color: var(--color-text-muted); flex-shrink: 0; }
.filter-tags { display: flex; gap: 4px; flex-wrap: wrap; }
.pill-tag {
  display: inline-flex; align-items: center;
  padding: 5px 12px; border-radius: 16px;
  font-size: 12px; font-weight: 500;
  color: var(--color-text-secondary);
  background: #fff; border: 1px solid var(--color-border);
  cursor: pointer; transition: all 0.12s; user-select: none;
}
.pill-tag:hover { border-color: var(--color-primary); color: var(--color-primary); }
.pill-tag.active {
  background: var(--color-primary); color: #fff;
  border-color: var(--color-primary); font-weight: 600;
}
.vendor-pill { border-radius: 16px; }
.vendor-pill.active { background: rgba(124,58,237,0.08); color: var(--color-primary); border-color: rgba(124,58,237,0.25); }
.vendor-cnt { font-style: normal; font-size: 10px; opacity: 0.65; margin-left: 3px; font-family: var(--font-mono); }

/* Loading */
.loading-wrap { padding: 40px 0; }

/* Grid */
.model-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }

/* Card */
.model-card {
  position: relative;
  overflow: hidden;
  background: #fff; border: 1px solid var(--color-border);
  border-radius: 8px; padding: 16px;
  height: 100%;
  box-sizing: border-box;
  display: flex; flex-direction: column; gap: 7px;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.15s;
}
.model-card:hover { border-color: #d0d0d0; box-shadow: 0 2px 8px rgba(0,0,0,0.06); }
.model-card-hot {
  border-color: rgba(255,107,53,0.38);
  background: #fff;
  box-shadow: 0 8px 24px rgba(255,107,53,0.11);
}
.model-card-hot::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 4px;
  background: #ff6b35;
}
.model-card-hot:hover {
  border-color: rgba(255,107,53,0.56);
  box-shadow: 0 12px 28px rgba(255,107,53,0.16);
  transform: translateY(-1px);
}

.card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.card-title-row { display: flex; align-items: center; gap: 6px; min-width: 0; flex: 1; }
.card-top-badges { display: flex; align-items: center; gap: 6px; flex-shrink: 0; min-width: 0; }
.status-indicator { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.status-indicator.online { background: #22c55e; box-shadow: 0 0 0 2px rgba(34,197,94,0.2); }
.status-indicator.offline { background: #f87171; box-shadow: 0 0 0 2px rgba(248,113,113,0.2); }
.card-unavailable {
  background: #fafafa;
  border-color: #e5e7eb;
  border-style: dashed;
}
.card-unavailable .model-name { color: var(--color-text-muted); }
.card-unavailable .price-val { color: var(--color-text-muted); }
.unavailable-badge {
  display: inline-flex; align-items: center;
  padding: 1px 6px; border-radius: 4px;
  font-size: 10px; font-weight: 600;
  background: #fee2e2; color: #dc2626;
  flex-shrink: 0;
}
.show-unavailable {
  display: flex; align-items: center; gap: 4px; margin-left: auto;
  font-size: 12px; color: var(--color-text-muted); cursor: pointer; white-space: nowrap;
}
.show-unavailable input { accent-color: var(--color-primary); }
.model-name {
  display: block;
  flex: 1 1 auto;
  min-width: 0;
  font-size: 13.5px; font-weight: 600; color: var(--color-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-family: var(--font-mono);
}
:deep(.model-name-tooltip) {
  max-width: min(520px, calc(100vw - 32px));
  word-break: break-all;
  font-family: var(--font-mono);
}
.provider-pill {
  flex-shrink: 0; padding: 2px 8px; border-radius: 4px;
  font-size: 11px; font-weight: 500;
  color: var(--color-text-muted); background: var(--color-bg-page);
  font-family: var(--font-mono);
}
.hot-card-badge {
  position: relative;
  overflow: hidden;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 24px;
  padding: 0 9px;
  border-radius: 6px;
  color: #fff;
  background: #ff6b35;
  border: 1px solid rgba(255,255,255,0.72);
  box-shadow: 0 7px 18px rgba(255,107,53,0.3), 0 0 0 2px rgba(255,107,53,0.12), inset 0 1px 0 rgba(255,255,255,0.22);
  font-size: 11px;
  font-weight: 800;
  line-height: 1;
  white-space: nowrap;
  text-shadow: 0 1px 1px rgba(154,52,18,0.22);
}
.hot-card-badge::after {
  display: none;
}
.hot-card-badge-mark {
  font-size: 9.5px;
  font-family: var(--font-mono);
  opacity: 0.98;
  letter-spacing: 0;
}

/* Capabilities */
.card-caps { display: flex; flex-wrap: wrap; gap: 4px; min-height: 22px; align-items: center; }
.cap-pill {
  padding: 1px 7px; border-radius: 4px;
  font-size: 11px; font-weight: 500;
  color: var(--color-text-muted); background: var(--color-bg-page);
  border: 1px solid var(--color-border-light);
}
.cap-pill-type {
  color: var(--color-primary);
  border-color: rgba(124,58,237,0.18);
  background: rgba(124,58,237,0.06);
}
.cap-pill-discount {
  color: #047857;
  border-color: rgba(16,185,129,0.28);
  background: linear-gradient(90deg, rgba(236,253,245,0.96), rgba(209,250,229,0.9));
  font-weight: 700;
  font-family: var(--font-mono);
}
.cap-pill-hot {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #f05a28;
  border-color: rgba(255,107,53,0.3);
  background: #fff1ec;
  font-weight: 800;
  box-shadow: 0 0 0 2px rgba(255,107,53,0.05);
}
.hot-pulse-dot {
  width: 5px;
  height: 5px;
  border-radius: 999px;
  background: currentColor;
  box-shadow: 0 0 0 0 currentColor;
  animation: hotDotPulse 1.15s ease-out infinite;
}
.cap-pill-sale {
  position: relative;
  overflow: hidden;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 1px 8px;
  color: #b45309;
  border-color: rgba(245,158,11,0.34);
  background: linear-gradient(90deg, rgba(255,251,235,0.96), rgba(254,243,199,0.94));
  font-family: var(--font-mono);
  font-weight: 700;
  animation: saleBadgePulse 1.8s ease-in-out infinite;
}
.cap-pill-sale::after {
  content: '';
  position: absolute;
  inset: 0;
  transform: translateX(-120%);
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.65), transparent);
  animation: saleBadgeSweep 2.8s ease-in-out infinite;
  pointer-events: none;
}
.cap-pill-sale.scheduled {
  color: #92400e;
  border-color: rgba(217,119,6,0.28);
  background: linear-gradient(90deg, rgba(255,251,235,0.94), rgba(254,249,195,0.9));
  animation-duration: 2.4s;
}
.sale-pulse-dot {
  width: 5px;
  height: 5px;
  border-radius: 999px;
  background: currentColor;
  box-shadow: 0 0 0 0 currentColor;
  animation: saleDotPulse 1s ease-out infinite;
}
.availability-meta {
  display: flex;
  align-items: center;
  min-height: 12px;
  font-size: 11px;
  color: var(--color-text-muted);
}
.availability-meta-placeholder {
  display: none;
}
:deep(.market-error-tooltip) {
  max-width: 320px;
  line-height: 1.55;
  word-break: break-word;
  color: #991b1b;
  background: #fff7f7;
  border: 1px solid #fca5a5;
  box-shadow: 0 10px 24px rgba(239, 68, 68, 0.14);
}
:deep(.market-error-tooltip .el-popper__arrow::before) {
  background: #fff7f7;
  border-color: #fca5a5;
}

/* Pricing */
.card-pricing {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--color-border-light); margin-top: 2px;
}
.price-block {
  display: flex; flex-direction: column; gap: 6px;
  padding: 10px 12px; border-radius: 8px;
  background: var(--color-bg-page);
  border: 1px solid var(--color-border-light);
  min-width: 0;
}
.price-block-full { grid-column: 1 / -1; }
.price-block-title { font-size: 11px; font-weight: 600; color: var(--color-text-secondary); }
.price-metric { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.price-metric-label { font-size: 10.5px; color: var(--color-text-muted); }
.price-value-row { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; }
.price-val { font-size: 13px; font-weight: 600; color: var(--color-text-primary); font-family: var(--font-mono); }
.price-val-discount { color: #047857; }
.price-val-cap { color: var(--color-text-secondary); }
.post-sale-price-row {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
  min-width: 0;
  margin-top: 1px;
  font-size: 10.5px;
  color: #92400e;
}
.post-sale-price-val {
  font-size: 11.5px;
  font-weight: 700;
  color: #78350f;
  font-family: var(--font-mono);
}
.post-sale-discount-badge {
  display: inline-flex;
  align-items: center;
  height: 17px;
  padding: 0 5px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
  color: #92400e;
  background: rgba(245,158,11,0.10);
  border: 1px solid rgba(245,158,11,0.22);
  font-family: var(--font-mono);
}
.price-discount-badge {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 6px;
  border-radius: 4px;
  font-size: 10.5px;
  font-weight: 700;
  line-height: 1;
  color: #047857;
  background: rgba(16,185,129,0.10);
  border: 1px solid rgba(16,185,129,0.22);
  font-family: var(--font-mono);
}

@keyframes saleBadgePulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(245,158,11,0); }
  50% { box-shadow: 0 0 0 3px rgba(245,158,11,0.16); }
}

@keyframes saleBadgeSweep {
  0%, 45% { transform: translateX(-120%); }
  75%, 100% { transform: translateX(120%); }
}

@keyframes saleDotPulse {
  0% { box-shadow: 0 0 0 0 currentColor; opacity: 1; }
  100% { box-shadow: 0 0 0 6px transparent; opacity: 0.55; }
}

@keyframes hotDotPulse {
  0% { box-shadow: 0 0 0 0 currentColor; opacity: 1; }
  100% { box-shadow: 0 0 0 5px transparent; opacity: 0.62; }
}

@keyframes hotBadgeSweep {
  0%, 44% { transform: translateX(-120%); }
  72%, 100% { transform: translateX(120%); }
}

/* Footer */
.card-bottom {
  display: flex; justify-content: space-between; align-items: center;
  margin-top: auto;
  padding-top: 10px; border-top: 1px solid var(--color-border-light);
}
.card-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.intro-btn {
  padding: 4px 0;
  border: 0;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: color 0.12s;
}
.intro-btn:hover { color: var(--color-primary); }
.docs-btn,
.recheck-btn {
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.12s;
}
.docs-btn:hover,
.recheck-btn:hover:not(:disabled) {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.recheck-btn:disabled {
  cursor: not-allowed;
  color: #94a3b8;
  background: #f8fafc;
}
.try-btn {
  padding: 4px 14px; border-radius: 6px;
  font-size: 12px; font-weight: 500;
  border: 1px solid var(--color-primary); background: transparent;
  color: var(--color-primary); cursor: pointer;
  font-family: var(--font-sans); transition: all 0.12s;
}
.try-btn:hover:not(:disabled) { background: var(--color-primary); color: #fff; }
.try-btn:disabled {
  opacity: 1; cursor: not-allowed;
  border-color: #d1d5db; color: #9ca3af; background: #f3f4f6;
}

/* Empty */
.empty-state { text-align: center; padding: 40px 0; }
.empty-text { color: var(--color-text-muted); font-size: 13px; }
.description-dialog-content {
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.8;
  color: var(--color-text-primary);
}

/* Responsive */
@media (max-width: 768px) {
  .search-wrap { width: 100%; }
  .filter-row { flex-direction: column; align-items: flex-start; }
  .model-grid { grid-template-columns: 1fr; }
  .card-pricing { grid-template-columns: 1fr; }
}
</style>
