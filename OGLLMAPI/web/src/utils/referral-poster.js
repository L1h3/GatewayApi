import QRCode from 'qrcode'

const POSTER_WIDTH = 1080
const POSTER_HEIGHT = 1920
const FONT_FAMILY = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif'

const logoCache = new Map()

export const REFERRAL_POSTER_TYPES = {
  USER_INVITE: 'user_invite',
  CHANNEL: 'channel',
  SALES: 'sales',
}

const THEMES = {
  [REFERRAL_POSTER_TYPES.USER_INVITE]: {
    mode: 'light',
    accent: '#7C3AED',
    accentSoft: '#EEE7FF',
    text: '#111827',
    muted: '#667085',
    title: '邀请好友一起使用 AI 网关',
    subtitle: '好友通过你的二维码注册成功后，邀请奖励自动进入你的个人余额。',
    badge: '好友邀请分享海报',
    edition: '普通用户邀请奖励 · 个人分享版',
    panelTitle: '好友扫码后能获得什么',
    codeLabel: '我的邀请码',
    actionLabel: '好友扫码注册',
    footerLeft: 'OG AI Center · Invite Friends',
    logo: {
      stop1: '#b79cff',
      stop2: '#8b5cf6',
      stop3: '#5b21b6',
      dark: '#2e1065',
    },
    features: ['快速体验多模型 AI 能力', 'Playground 在线调试', '创建 API Key 接入应用', '用量、余额随时可查'],
  },
  [REFERRAL_POSTER_TYPES.CHANNEL]: {
    mode: 'dark',
    accent: '#35D6B2',
    accentSoft: '#D4F8EF',
    accentDark: '#0F766E',
    bg: '#071C24',
    text: '#F8FAFC',
    muted: '#B7CAD3',
    title: '为客户和团队统一接入 AI 能力',
    subtitle: '多模型统一入口，调用透明，余额可控，团队使用更省心。',
    badge: '渠道专属推广海报',
    edition: '企业级 AI 网关 · 渠道合作版',
    panelTitle: '统一接入 AI 的关键优势',
    codeLabel: '渠道推广码',
    actionLabel: '扫码开通 AI 网关',
    footerLeft: 'OG AI Center · Enterprise AI Gateway',
    footerRight: 'Channel Growth',
    logo: {
      stop1: '#5EEAD4',
      stop2: '#14B8A6',
      stop3: '#0F766E',
      dark: '#042F2E',
    },
    features: ['一站接入主流 AI 模型', 'API Key 和用量统一管理', '团队成员快速开通', '用量账单清晰可查'],
  },
  [REFERRAL_POSTER_TYPES.SALES]: {
    mode: 'dark',
    accent: '#62D2FF',
    accentSoft: '#DDF3FF',
    accentDark: '#0369A1',
    bg: '#111827',
    text: '#F9FAFB',
    muted: '#C7D2FE',
    title: '从 0 到 1 快速接入 AI 应用能力',
    subtitle: '面向开发者和团队，注册、充值、创建 API Key 后即可开始调用。',
    badge: '销售专属推广海报',
    edition: '企业级 AI 网关 · 内部销售版',
    panelTitle: '快速接入 AI 的关键优势',
    codeLabel: '销售推广码',
    actionLabel: '扫码注册，立即体验',
    footerLeft: 'OG AI Center · Build AI Faster',
    footerRight: 'Sales Lead',
    logo: {
      stop1: '#7DD3FC',
      stop2: '#38BDF8',
      stop3: '#2563EB',
      dark: '#0B1F4D',
    },
    features: ['无需分别对接多个模型平台', '模型市场和 API 文档齐全', '在线充值，余额透明', '专属顾问协助开通'],
  },
}

function posterTheme(type) {
  return THEMES[type] || THEMES[REFERRAL_POSTER_TYPES.USER_INVITE]
}

function money(value) {
  return Number(value || 0).toFixed(2)
}

function setFont(ctx, size, weight = 600) {
  ctx.font = `${weight} ${size}px ${FONT_FAMILY}`
}

function roundRect(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2)
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + width, y, x + width, y + height, r)
  ctx.arcTo(x + width, y + height, x, y + height, r)
  ctx.arcTo(x, y + height, x, y, r)
  ctx.arcTo(x, y, x + width, y, r)
  ctx.closePath()
}

function fillRoundRect(ctx, x, y, width, height, radius, fillStyle, strokeStyle = null, lineWidth = 1) {
  roundRect(ctx, x, y, width, height, radius)
  ctx.fillStyle = fillStyle
  ctx.fill()
  if (strokeStyle) {
    ctx.lineWidth = lineWidth
    ctx.strokeStyle = strokeStyle
    ctx.stroke()
  }
}

function drawWrappedText(ctx, text, x, y, maxWidth, lineHeight, maxLines = 3) {
  const chars = String(text || '').split('')
  const lines = []
  let current = ''
  chars.forEach(char => {
    const test = `${current}${char}`
    if (ctx.measureText(test).width > maxWidth && current) {
      lines.push(current)
      current = char
    } else {
      current = test
    }
  })
  if (current) lines.push(current)
  lines.slice(0, maxLines).forEach((line, index) => {
    ctx.fillText(line, x, y + index * lineHeight)
  })
}

function drawPill(ctx, x, y, width, height, text, theme, variant = 'dark') {
  const isLight = theme.mode === 'light'
  const fill = variant === 'light'
    ? theme.accentSoft
    : isLight
      ? theme.accentSoft
      : theme.mode === 'dark'
        ? `${theme.accent}22`
        : theme.accentSoft
  const stroke = isLight ? '#DDD6FE' : 'rgba(255,255,255,0.14)'
  fillRoundRect(ctx, x, y, width, height, height / 2, fill, stroke, 1.2)
  setFont(ctx, 26, 850)
  ctx.fillStyle = isLight ? theme.accent : theme.mode === 'dark' ? '#CFFAF0' : theme.accent
  if (theme === THEMES[REFERRAL_POSTER_TYPES.SALES]) ctx.fillStyle = '#D7EEFF'
  ctx.fillText(text, x + 30, y + 38)
}

function applyShadow(ctx, blur = 24, color = 'rgba(0,0,0,0.16)', offsetY = 20) {
  ctx.shadowColor = color
  ctx.shadowBlur = blur
  ctx.shadowOffsetX = 0
  ctx.shadowOffsetY = offsetY
}

function clearShadow(ctx) {
  ctx.shadowColor = 'transparent'
  ctx.shadowBlur = 0
  ctx.shadowOffsetX = 0
  ctx.shadowOffsetY = 0
}

function drawGrain(ctx, light = false) {
  ctx.save()
  ctx.globalAlpha = light ? 0.18 : 0.13
  for (let y = 18; y < POSTER_HEIGHT; y += 54) {
    for (let x = 9; x < POSTER_WIDTH; x += 64) {
      ctx.fillStyle = light ? (x % 3 ? '#C4B5FD' : '#2DD4BF') : '#FFFFFF'
      ctx.beginPath()
      ctx.arc(x + ((y / 54) % 2) * 18, y, 1.15, 0, Math.PI * 2)
      ctx.fill()
    }
  }
  ctx.restore()
}

function drawDarkBackground(ctx, theme) {
  ctx.fillStyle = theme.bg
  ctx.fillRect(0, 0, POSTER_WIDTH, POSTER_HEIGHT)

  const glow = ctx.createRadialGradient(910, 172, 20, 910, 172, 345)
  glow.addColorStop(0, `${theme.accent}38`)
  glow.addColorStop(1, `${theme.accent}00`)
  ctx.fillStyle = glow
  ctx.beginPath()
  ctx.arc(910, 172, 345, 0, Math.PI * 2)
  ctx.fill()

  const warm = ctx.createRadialGradient(118, 1720, 20, 118, 1720, 415)
  warm.addColorStop(0, 'rgba(243, 201, 105, 0.16)')
  warm.addColorStop(1, 'rgba(243, 201, 105, 0)')
  ctx.fillStyle = warm
  ctx.beginPath()
  ctx.arc(118, 1720, 415, 0, Math.PI * 2)
  ctx.fill()

  ctx.save()
  ctx.globalAlpha = 0.13
  ctx.strokeStyle = '#FFFFFF'
  ctx.lineWidth = 1
  for (let x = 0; x <= POSTER_WIDTH; x += 72) {
    ctx.beginPath()
    ctx.moveTo(x, 0)
    ctx.lineTo(x - 240, POSTER_HEIGHT)
    ctx.stroke()
  }
  ctx.restore()

  ctx.save()
  ctx.strokeStyle = theme.accent
  ctx.globalAlpha = 0.24
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.moveTo(-120, 620)
  ctx.bezierCurveTo(230, 440, 360, 900, 730, 700)
  ctx.bezierCurveTo(920, 600, 1040, 460, 1220, 540)
  ctx.stroke()
  ctx.restore()

  drawGrain(ctx, false)
  fillRoundRect(ctx, 54, 58, 972, 1804, 46, 'rgba(255,255,255,0.045)', 'rgba(255,255,255,0.16)', 1)
}

function drawLightBackground(ctx) {
  ctx.fillStyle = '#FFFCF7'
  ctx.fillRect(0, 0, POSTER_WIDTH, POSTER_HEIGHT)
  drawGrain(ctx, true)

  ctx.fillStyle = 'rgba(124, 58, 237, 0.10)'
  ctx.beginPath()
  ctx.arc(932, 198, 320, 0, Math.PI * 2)
  ctx.fill()

  ctx.fillStyle = 'rgba(45, 212, 191, 0.16)'
  ctx.beginPath()
  ctx.arc(72, 1748, 420, 0, Math.PI * 2)
  ctx.fill()

  ctx.save()
  ctx.strokeStyle = 'rgba(124, 58, 237, 0.10)'
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.moveTo(-120, 545)
  ctx.bezierCurveTo(250, 455, 350, 840, 620, 690)
  ctx.bezierCurveTo(820, 580, 920, 435, 1220, 500)
  ctx.stroke()
  ctx.restore()

  fillRoundRect(ctx, 54, 58, 972, 1804, 46, 'rgba(255,255,255,0.76)', '#E9D5FF', 1)
}

async function themedLogoSrc(theme) {
  const cacheKey = `${theme.logo.stop1}-${theme.logo.stop2}-${theme.logo.stop3}`
  if (logoCache.has(cacheKey)) return logoCache.get(cacheKey)

  const promise = fetch('/og-logo.svg')
    .then(response => response.ok ? response.text() : Promise.reject(new Error('logo not found')))
    .then(svg => {
      const themed = svg
        .replace('#b79cff', theme.logo.stop1)
        .replace('#8b5cf6', theme.logo.stop2)
        .replace('#5b21b6', theme.logo.stop3)
        .replace(/#2e1065/g, theme.logo.dark)
      return `data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(themed)))}`
    })
    .catch(() => '/og-logo.svg')

  logoCache.set(cacheKey, promise)
  return promise
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = reject
    img.src = src
  })
}

async function drawLogo(ctx, theme) {
  const logoSrc = await themedLogoSrc(theme)
  try {
    const logo = await loadImage(logoSrc)
    ctx.drawImage(logo, 900, 120, 64, 64)
  } catch {
    const gradient = ctx.createLinearGradient(900, 120, 964, 184)
    gradient.addColorStop(0, theme.logo.stop1)
    gradient.addColorStop(0.5, theme.logo.stop2)
    gradient.addColorStop(1, theme.logo.stop3)
    fillRoundRect(ctx, 900, 120, 64, 64, 14, gradient)
    setFont(ctx, 34, 850)
    ctx.fillStyle = '#FFFFFF'
    ctx.textAlign = 'center'
    ctx.fillText('G', 932, 164)
    ctx.textAlign = 'left'
  }
}

function drawHeader(ctx, theme) {
  setFont(ctx, 38, 850)
  ctx.fillStyle = theme.accent
  ctx.fillText('OG AI CENTER', 94, 150)

  setFont(ctx, 26, 750)
  ctx.fillStyle = theme.muted
  ctx.fillText(theme.edition, 94, 198)

  drawPill(ctx, 94, 258, theme.mode === 'light' ? 342 : 342, 58, theme.badge, theme, theme.mode)
}

function drawFeaturePanel(ctx, theme) {
  const isLight = theme.mode === 'light'
  const x = 94
  const y = isLight ? 706 : 704
  const width = 892
  const height = isLight ? 408 : 408
  const panelFill = isLight ? 'rgba(255,255,255,0.72)' : 'rgba(255,255,255,0.075)'
  const itemFill = isLight ? 'rgba(255,255,255,0.78)' : 'rgba(255,255,255,0.065)'
  const border = isLight ? '#EEF2F7' : 'rgba(255,255,255,0.13)'
  const itemBorder = isLight ? '#EEF2F7' : 'rgba(255,255,255,0.10)'

  fillRoundRect(ctx, x, y, width, height, 32, panelFill, border, 1)
  setFont(ctx, 34, 850)
  ctx.fillStyle = theme.text
  ctx.fillText(theme.panelTitle, x + 40, y + 68)

  const positions = [
    [x + 40, y + 120],
    [x + 454, y + 120],
    [x + 40, y + 238],
    [x + 454, y + 238],
  ]
  theme.features.forEach((feature, index) => {
    const [itemX, itemY] = positions[index]
    fillRoundRect(ctx, itemX, itemY, 382, 92, 22, itemFill, itemBorder, 1)
    ctx.fillStyle = theme.accent
    ctx.beginPath()
    ctx.arc(itemX + 31, itemY + 45, 8, 0, Math.PI * 2)
    ctx.fill()
    setFont(ctx, isLight ? 25 : 25, 760)
    ctx.fillStyle = theme.text
    ctx.fillText(feature, itemX + 54, itemY + 55)
  })
}

async function drawQrBlock(ctx, theme, options) {
  const isLight = theme.mode === 'light'
  const x = 94
  const y = isLight ? 1214 : 1214
  const width = 892
  const height = isLight ? 482 : 482

  applyShadow(ctx, 24, isLight ? 'rgba(124,58,237,0.10)' : 'rgba(0,0,0,0.18)', 18)
  fillRoundRect(ctx, x, y, width, height, 36, '#F8FAFC')
  clearShadow(ctx)

  fillRoundRect(ctx, x + 32, y + 32, 392, 392, 28, '#FFFFFF', '#E5E7EB', 1)
  const qrCanvas = document.createElement('canvas')
  await QRCode.toCanvas(qrCanvas, options.link, {
    width: 332,
    margin: 2,
    errorCorrectionLevel: 'M',
    color: { dark: '#111827', light: '#FFFFFF' },
  })
  ctx.drawImage(qrCanvas, x + 62, y + 62, 332, 332)

  setFont(ctx, 24, 780)
  ctx.fillStyle = '#6B7280'
  ctx.textAlign = 'center'
  ctx.fillText('扫码注册 · 立即体验', x + 228, y + 454)
  ctx.textAlign = 'left'

  setFont(ctx, 32, 850)
  ctx.fillStyle = '#111827'
  ctx.fillText(theme.codeLabel, x + 476, y + 78)

  setFont(ctx, 52, 900)
  ctx.fillStyle = '#111827'
  ctx.fillText(options.code || '-', x + 476, y + 152)

  fillRoundRect(ctx, x + 476, y + 236, 332, 68, 16, theme.accentSoft)
  setFont(ctx, 27, 850)
  ctx.fillStyle = isLight ? theme.accent : theme.accentDark
  ctx.fillText(theme.actionLabel, x + 504, y + 280)

  setFont(ctx, 26, 750)
  ctx.fillStyle = '#4B5563'
  if (isLight) {
    const amount = money(options.rewardAmount)
    ctx.fillText(`奖励示例：¥ ${amount} / 人。`, x + 476, y + 360)
    ctx.fillText('实际金额以系统最新设置为准。', x + 476, y + 400)
  } else {
    drawWrappedText(ctx, options.description || '注册后即可进入平台体验。', x + 476, y + 360, 350, 38, 2)
  }
}

function drawFooter(ctx, theme, options) {
  const isLight = theme.mode === 'light'
  setFont(ctx, 24, 760)
  ctx.fillStyle = theme.muted
  ctx.fillText(theme.footerLeft, 94, 1792)

  setFont(ctx, 24, 850)
  ctx.textAlign = 'right'
  ctx.fillStyle = isLight ? '#10B981' : '#F3C969'
  const footerRight = isLight ? `Reward ¥ ${money(options.rewardAmount)}` : theme.footerRight
  ctx.fillText(footerRight, 986, 1792)
  ctx.textAlign = 'left'
}

async function drawPoster(ctx, type, options) {
  const theme = posterTheme(type)
  ctx.clearRect(0, 0, POSTER_WIDTH, POSTER_HEIGHT)

  if (theme.mode === 'light') drawLightBackground(ctx)
  else drawDarkBackground(ctx, theme)

  drawHeader(ctx, theme)
  await drawLogo(ctx, theme)

  setFont(ctx, theme.mode === 'light' ? 64 : 66, 900)
  ctx.fillStyle = theme.text
  drawWrappedText(ctx, theme.title, 94, theme.mode === 'light' ? 430 : 430, 850, 78, 2)

  setFont(ctx, 31, 760)
  ctx.fillStyle = theme.muted
  drawWrappedText(ctx, theme.subtitle, 94, theme.mode === 'light' ? 548 : 612, 700, 48, 3)

  drawFeaturePanel(ctx, theme)
  await drawQrBlock(ctx, theme, options)
  drawFooter(ctx, theme, options)
}

export async function renderReferralPoster(canvas, options) {
  if (!canvas || !options?.link) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  canvas.width = POSTER_WIDTH
  canvas.height = POSTER_HEIGHT
  await drawPoster(ctx, options.type || REFERRAL_POSTER_TYPES.USER_INVITE, options)
}

export async function createReferralPosterDataUrl(options) {
  const canvas = document.createElement('canvas')
  await renderReferralPoster(canvas, options)
  return canvas.toDataURL('image/png')
}

export async function downloadReferralPoster(options, filename) {
  const url = await createReferralPosterDataUrl(options)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || `${options?.code || 'referral-poster'}.png`
  a.click()
}

