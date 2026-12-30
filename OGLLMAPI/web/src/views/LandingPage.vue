<template>
  <div ref="pageRef" class="landing-page" data-i18n-skip>
    <header class="topbar">
      <div class="topbar-inner">
        <a class="brand" href="#top" aria-label="OG AI Center" @click.prevent="scrollToTop">
          <img class="brand-logo" src="/og-logo.svg" alt="" />
          <span>OG AI Center</span>
        </a>
        <nav class="nav" :aria-label="copy.navLabel">
          <a href="#products" @click.prevent="scrollToSection('products')">{{ copy.nav.products }}</a>
          <a href="#models" @click.prevent="scrollToSection('models')">{{ copy.nav.models }}</a>
          <a href="#why" @click.prevent="scrollToSection('why')">{{ copy.nav.why }}</a>
          <a href="#start" @click.prevent="scrollToSection('start')">{{ copy.nav.start }}</a>
        </nav>
        <div class="actions">
          <button
            class="lang-toggle"
            type="button"
            :title="langToggleLabel"
            :aria-label="langToggleLabel"
            @click="toggleLang"
          >
            {{ langToggleText }}
          </button>
          <RouterLink class="btn btn-ghost" :to="loginRoute">{{ copy.actions.login }}</RouterLink>
          <RouterLink class="btn btn-primary" :to="registerRoute">{{ copy.actions.trial }}</RouterLink>
        </div>
      </div>
    </header>

    <main id="top">
      <section class="hero">
        <div class="hero-inner">
          <h1 class="reveal">{{ copy.hero.titleTop }}<br><span class="highlight">{{ copy.hero.titleHighlight }}</span></h1>
          <p class="hero-subtitle reveal">{{ copy.hero.subtitle }}</p>
          <div class="hero-cta reveal">
            <RouterLink class="btn btn-dark" :to="registerRoute">{{ copy.hero.primaryCta }}</RouterLink>
            <a class="btn btn-ghost" href="#products" @click.prevent="scrollToSection('products')">{{ copy.hero.secondaryCta }}</a>
          </div>

        </div>
      </section>

      <section class="section" id="products">
        <div class="section-inner">
          <div class="section-head reveal">
            <div class="section-kicker">{{ copy.products.kicker }}</div>
            <h2>{{ copy.products.title }}</h2>
            <p class="lead">{{ copy.products.lead }}</p>
          </div>

          <div class="product-grid">
            <article
              v-for="product in copy.products.items"
              :key="product.id"
              :class="['product-card', 'reveal', { dark: product.dark }]"
            >
              <h3>{{ product.title }}</h3>
              <p>{{ product.description }}</p>
              <RouterLink class="btn" :to="registerRoute">{{ product.cta }}</RouterLink>
              <span class="card-lines"></span>
            </article>
          </div>
        </div>
      </section>

      <section class="model-band" id="models">
        <div class="section-inner">
          <div class="section-head reveal">
            <div class="section-kicker">{{ copy.models.kicker }}</div>
            <h2>{{ copy.models.title }}</h2>
          </div>
          <div class="model-strip reveal">
            <div v-for="model in copy.models.items" :key="model.id" class="model-tile">
              <strong>{{ model.title }}</strong>
              <span>{{ model.description }}</span>
            </div>
          </div>
        </div>
      </section>

      <section class="section why" id="why">
        <div class="section-inner">
          <div class="section-head reveal">
            <div class="section-kicker">{{ copy.why.kicker }}</div>
            <h2>{{ copy.why.title }}</h2>
          </div>
          <div class="why-grid">
            <article
              v-for="item in copy.why.items"
              :key="item.id"
              :class="['why-card', 'reveal', { dark: item.dark }]"
            >
              <h3>{{ item.title }}</h3>
              <div class="metric">{{ item.metric }}</div>
              <p>{{ item.description }}</p>
            </article>
          </div>
        </div>
      </section>

      <section class="section steps" id="start">
        <div class="section-inner">
          <div class="section-head reveal">
            <div class="section-kicker">{{ copy.start.kicker }}</div>
            <h2>{{ copy.start.title }}</h2>
          </div>
          <div class="step-row">
            <article v-for="step in copy.start.steps" :key="step.no" class="step-card reveal">
              <div class="step-head">
                <div class="step-no">{{ step.no }}</div>
                <span class="step-label">{{ step.label }}</span>
              </div>
              <h3>{{ step.title }}</h3>
              <p>{{ step.description }}</p>
              <div class="step-tags">
                <span v-for="tag in step.tags" :key="tag">{{ tag }}</span>
              </div>
            </article>
          </div>
        </div>
      </section>

      <section class="cta">
        <div class="section-inner reveal">
          <h2>{{ copy.cta.title }}</h2>
          <p>{{ copy.cta.description }}</p>
          <div class="cta-actions">
            <RouterLink class="btn btn-dark" :to="registerRoute">{{ copy.cta.primary }}</RouterLink>
            <RouterLink class="btn btn-ghost" :to="loginRoute">{{ copy.cta.secondary }}</RouterLink>
          </div>
        </div>
      </section>
    </main>

    <footer class="footer">
      <span>{{ t('brand.copyright') }}</span>
      <span>引元星河（苏州）信息科技有限公司</span>
      <a href="mailto:notes@og.tech">官方邮箱：notes@og.tech</a>
      <a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer">苏ICP备2025220215号-1</a>
    </footer>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { setLanguage } from '../i18n'

const pageRef = ref(null)
const loginRoute = { path: '/login' }
const registerRoute = { path: '/login', query: { mode: 'register' } }
const { locale, t } = useI18n()
const currentLang = computed(() => locale.value)
const copy = computed(() => landingCopy[currentLang.value === 'en' ? 'en' : 'zh'])
const langToggleText = computed(() => (currentLang.value === 'zh' ? 'EN' : '中'))
const langToggleLabel = computed(() => copy.value.language.switchLabel)

let revealObserver
let revealScrollFrame = null

function scrollToTop() {
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function scrollToSection(id) {
  const target = document.getElementById(id)
  if (!target) return
  const top = target.getBoundingClientRect().top + window.scrollY - 76
  window.scrollTo({ top, behavior: 'smooth' })
}

function syncRevealNodes() {
  const reveals = Array.from(pageRef.value?.querySelectorAll('.reveal') || [])
  if (!('IntersectionObserver' in window)) {
    reveals.forEach(node => node.classList.add('in'))
    return
  }

  if (!revealObserver) {
    revealObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) entry.target.classList.add('in')
      })
    }, { threshold: 0.12 })
  }

  reveals.forEach((node) => {
    const rect = node.getBoundingClientRect()
    if (rect.top < window.innerHeight * 0.96 && rect.bottom > 0) {
      node.classList.add('in')
    }
    revealObserver.observe(node)
  })
}

function queueRevealSync() {
  if (revealScrollFrame !== null) return
  revealScrollFrame = window.requestAnimationFrame(() => {
    revealScrollFrame = null
    syncRevealNodes()
  })
}

function toggleLang() {
  setLanguage(currentLang.value === 'zh' ? 'en' : 'zh')
}

watch(currentLang, async () => {
  await nextTick()
  syncRevealNodes()
})

onMounted(() => {
  syncRevealNodes()
  window.addEventListener('scroll', queueRevealSync, { passive: true })
  window.addEventListener('resize', queueRevealSync)
})

onUnmounted(() => {
  revealObserver?.disconnect()
  window.removeEventListener('scroll', queueRevealSync)
  window.removeEventListener('resize', queueRevealSync)
  if (revealScrollFrame !== null) {
    window.cancelAnimationFrame(revealScrollFrame)
    revealScrollFrame = null
  }
})

const landingCopy = {
  zh: {
    language: { switchLabel: '切换到英文' },
    navLabel: '页面导航',
    nav: { products: '产品', models: '模型', why: '优势', start: '开始使用' },
    actions: { login: '登录', trial: '免费试用' },
    hero: {
      titleTop: '一个入口',
      titleHighlight: '管清 AI 调用',
      subtitle: '统一接入 DeepSeek、GPT、Qwen 与多模态模型，集中管理 Token、组织、Key 和成本。',
      primaryCta: '立即免费试用 →',
      secondaryCta: '查看产品能力',
      previewAlt: 'OG AI Center 模型市场界面预览',
    },
    products: {
      kicker: '全流程产品矩阵',
      title: '从模型接入到成本核算，一套后台管清楚',
      lead: '把后台能力拆成清晰模块，让新用户注册前就知道进来能解决什么问题。',
      items: [
        {
          id: 'market',
          title: '开箱即用的大模型市场',
          description: '发布一次模型，用户即可在模型市场查看类型、价格、折扣、活动价和热度标签。',
          cta: '立即体验',
          dark: true,
        },
        {
          id: 'cost',
          title: '组织、Token 与成本管理',
          description: '按组织、用户、项目、模型和 Key 追踪调用消耗，费用归属不再靠人工对账。',
          cta: '查看方案',
          dark: false,
        },
        {
          id: 'key-control',
          title: 'API Key 权限与额度控制',
          description: '支持 Key 分发、频率限制、每日额度、模型白名单和调用日志审计。',
          cta: '开始配置',
          dark: false,
        },
        {
          id: 'routing',
          title: '模型路由与计费策略',
          description: '统一接入 OpenAI 兼容协议，集中管理平台售价、官方价、活动价和计费模式。',
          cta: '了解更多',
          dark: true,
        },
      ],
    },
    models: {
      kicker: '多模型能力',
      title: '覆盖主流模型类型，让团队直接选、直接用',
      items: [
        { id: 'language', title: '语言', description: 'DeepSeek、GPT、Qwen、Claude 等文本对话与推理模型。' },
        { id: 'vectors', title: '向量', description: 'Embedding 模型统一对外发布，便于知识库和检索接入。' },
        { id: 'image', title: '图像', description: '文生图、图像生成与多模态模型统一展示和计费。' },
        { id: 'video', title: '视频', description: '按秒计费、任务式模型和视频生成服务集中管理。' },
        { id: 'more', title: '更多', description: '语音、重排序、内部模型和自定义供应商持续接入。' },
      ],
    },
    why: {
      kicker: '为什么选择 OG AI Center',
      title: '让 AI 调用可管控、可核算',
      items: [
        { id: 'unified-access', title: '统一接入', metric: '1 个入口', description: '团队不再重复维护多个供应商、多个协议和多套 Key。', dark: true },
        { id: 'transparent-cost', title: '成本透明', metric: '5 维追踪', description: '按用户、组织、模型、API Key、时间维度追踪 Token 和费用。', dark: false },
        { id: 'permissions', title: '权限可控', metric: 'Key 级策略', description: '不同团队使用不同模型、额度和频率，不再共享不可控密钥。', dark: false },
        { id: 'operations', title: '运营灵活', metric: '活动价', description: '支持限时活动价、折扣、热门模型标签，帮助用户快速发现模型。', dark: true },
      ],
    },
    start: {
      kicker: '开始使用',
      title: '组织和个人都能快速开始试用',
      steps: [
        {
          no: '01',
          label: '身份选择',
          title: '注册组织 / 用户账号',
          description: '团队选择组织账号，方便管理成员和额度；个人用户可直接注册账号开始试用。',
          tags: ['组织试用', '个人试用'],
        },
        {
          no: '02',
          label: '接入准备',
          title: '选择模型并创建 API Key',
          description: '组织可按项目或成员分配 Key；个人可创建自己的 Key，直接接入应用测试。',
          tags: ['模型市场', 'API Key'],
        },
        {
          no: '03',
          label: '用量闭环',
          title: '开始调用并查看用量',
          description: '组织查看成员、模型和成本归属；个人查看自己的 Token、余额和调用记录。',
          tags: ['Token', '余额', '成本'],
        },
      ],
    },
    cta: {
      title: '准备统一管控 AI 调用了吗？',
      description: '组织或个人都可以注册试用，从一个模型和一个 API Key 开始。',
      primary: '免费注册试用 →',
      secondary: '已有账号登录',
    },
  },
  en: {
    language: { switchLabel: 'Switch to Chinese' },
    navLabel: 'Page navigation',
    nav: { products: 'Product', models: 'Models', why: 'Why OG', start: 'Get started' },
    actions: { login: 'Sign in', trial: 'Free trial' },
    hero: {
      titleTop: 'One gateway',
      titleHighlight: 'for governed AI usage',
      subtitle: 'Unify DeepSeek, GPT, Qwen, and multimodal models while managing tokens, organizations, keys, and costs in one place.',
      primaryCta: 'Start free trial →',
      secondaryCta: 'Explore product',
      previewAlt: 'OG AI Center model marketplace interface preview',
    },
    products: {
      kicker: 'End-to-end product suite',
      title: 'One console for model access, operations, and cost accounting',
      lead: 'Clear product modules help new users understand exactly what they can solve before signing up.',
      items: [
        {
          id: 'market',
          title: 'Ready-to-use model marketplace',
          description: 'Publish a model once so users can review model type, pricing, discounts, promotional prices, and popularity labels.',
          cta: 'Try now',
          dark: true,
        },
        {
          id: 'cost',
          title: 'Organization, token, and cost management',
          description: 'Track usage by organization, user, project, model, and API key so cost ownership no longer depends on manual reconciliation.',
          cta: 'View plan',
          dark: false,
        },
        {
          id: 'key-control',
          title: 'API key permissions and quota control',
          description: 'Manage key distribution, rate limits, daily quotas, model allowlists, and call audit logs from one place.',
          cta: 'Configure',
          dark: false,
        },
        {
          id: 'routing',
          title: 'Model routing and pricing strategy',
          description: 'Expose OpenAI-compatible APIs while centrally managing platform prices, upstream costs, promotions, and billing modes.',
          cta: 'Learn more',
          dark: true,
        },
      ],
    },
    models: {
      kicker: 'Multi-model capabilities',
      title: 'Cover mainstream model types so teams can choose and use them directly',
      items: [
        { id: 'language', title: 'Language', description: 'DeepSeek, GPT, Qwen, Claude, and other chat and reasoning models.' },
        { id: 'vectors', title: 'Vectors', description: 'Publish embedding models consistently for knowledge base and retrieval use cases.' },
        { id: 'image', title: 'Image', description: 'Manage text-to-image, image generation, and multimodal models with unified billing.' },
        { id: 'video', title: 'Video', description: 'Centralize task-based video generation models with per-second billing support.' },
        { id: 'more', title: 'More', description: 'Continuously onboard speech, rerank, internal, and custom channel models.' },
      ],
    },
    why: {
      kicker: 'Why choose OG AI Center',
      title: 'Make AI usage governable, observable, and accountable',
      items: [
        { id: 'unified-access', title: 'Unified access', metric: '1 gateway', description: 'Teams no longer maintain scattered providers, protocols, and key sets.', dark: true },
        { id: 'transparent-cost', title: 'Transparent cost', metric: '5 dimensions', description: 'Trace tokens and spend by user, organization, model, API key, and time.', dark: false },
        { id: 'permissions', title: 'Controlled permissions', metric: 'Key policies', description: 'Assign different models, quotas, and rate limits without sharing uncontrolled keys.', dark: false },
        { id: 'operations', title: 'Flexible operations', metric: 'Promotions', description: 'Support limited-time prices, discounts, and hot model labels to help users discover models faster.', dark: true },
      ],
    },
    start: {
      kicker: 'Get started',
      title: 'Organizations and individuals can start a trial quickly',
      steps: [
        {
          no: '01',
          label: 'Identity',
          title: 'Create an organization or user account',
          description: 'Teams can use organization accounts to manage members and quotas. Individual users can register and start testing directly.',
          tags: ['Organization', 'Individual'],
        },
        {
          no: '02',
          label: 'Setup',
          title: 'Choose models and create an API key',
          description: 'Organizations can assign keys by project or member. Individuals can create their own keys and test integrations.',
          tags: ['Marketplace', 'API Key'],
        },
        {
          no: '03',
          label: 'Usage loop',
          title: 'Start calling and review usage',
          description: 'Organizations can inspect members, models, and cost ownership. Individuals can review tokens, balance, and call records.',
          tags: ['Tokens', 'Balance', 'Cost'],
        },
      ],
    },
    cta: {
      title: 'Ready to govern AI usage from one place?',
      description: 'Organizations and individuals can start a trial with one model and one API key.',
      primary: 'Register for free →',
      secondary: 'Sign in',
    },
  },
}
</script>

<style scoped>
.landing-page {
  --ink: #151927;
  --muted: #667085;
  --light: #f6f7fb;
  --line: rgba(31, 36, 54, 0.12);
  --purple: #8b5cf6;
  --purple-2: #8b5cf6;
  --purple-light: #b79cff;
  --purple-deep: #5b21b6;
  --blue: #7c3aed;
  --cyan: #b79cff;
  --green: #17b26a;
  --dark: #292c3d;
  --card: #f1f0ff;
  --brand-gradient: linear-gradient(135deg, var(--purple-light) 0%, var(--purple) 48%, var(--purple-deep) 100%);
  --brand-gradient-hover: linear-gradient(135deg, #c4b5fd 0%, #7c3aed 48%, #4c1d95 100%);
  --shadow: 0 28px 90px rgba(91, 33, 182, 0.16);
  min-height: 100vh;
  color: var(--ink);
  background: #fff;
  overflow-x: hidden;
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
}

.landing-page * {
  box-sizing: border-box;
}

.landing-page a {
  color: inherit;
  text-decoration: none;
}

.topbar {
  position: fixed;
  inset: 0 0 auto 0;
  z-index: 50;
  height: 72px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, 0.86);
  border-bottom: 1px solid rgba(91, 33, 182, 0.07);
  box-shadow: 0 14px 40px rgba(31, 36, 54, 0.06);
  backdrop-filter: blur(20px);
}

.topbar-inner {
  width: min(1320px, calc(100% - 56px));
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 230px;
  padding: 6px 10px 6px 6px;
  border-radius: 16px;
  color: #171b2a;
  font-size: 22px;
  font-weight: 850;
  letter-spacing: 0;
  transition: background 180ms ease, opacity 180ms ease;
}

.brand:hover,
.brand:focus-visible {
  background: rgba(139, 92, 246, 0.07);
  outline: none;
}

.brand-logo {
  width: 40px;
  height: 40px;
  display: block;
  flex: 0 0 auto;
  filter: drop-shadow(0 8px 18px rgba(91, 33, 182, 0.2));
}

.nav {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 4px;
  border: 1px solid rgba(31, 36, 54, 0.08);
  border-radius: 999px;
  color: #283044;
  background: rgba(248, 247, 252, 0.78);
  box-shadow: 0 10px 28px rgba(31, 36, 54, 0.05);
  font-size: 15px;
  font-weight: 800;
}

.nav a {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 38px;
  padding: 0 17px;
  border-radius: 999px;
  transition: color 180ms ease, background 180ms ease, box-shadow 180ms ease;
}

.nav a:hover,
.nav a:focus-visible {
  color: var(--purple);
  background: #fff;
  box-shadow: 0 8px 20px rgba(31, 36, 54, 0.07);
  outline: none;
}

.actions {
  min-width: 230px;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.lang-toggle {
  height: 40px;
  min-width: 46px;
  padding: 0 13px;
  border: 1px solid rgba(31, 36, 54, 0.09);
  border-radius: 14px;
  color: #283044;
  background: rgba(255, 255, 255, 0.9);
  box-shadow: 0 8px 18px rgba(31, 36, 54, 0.05);
  font: inherit;
  font-size: 13px;
  font-weight: 850;
  cursor: pointer;
  transition: color 180ms ease, background 180ms ease, border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
}

.lang-toggle:hover,
.lang-toggle:focus-visible {
  color: var(--purple);
  background: #f6f3ff;
  border-color: rgba(109, 53, 255, 0.34);
}

.lang-toggle:focus-visible {
  outline: 3px solid rgba(91, 33, 182, 0.22);
  outline-offset: 3px;
}

.lang-toggle:hover {
  transform: translateY(-1px);
}

.btn {
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 999px;
  padding: 12px 22px;
  font-size: 16px;
  font-weight: 900;
  letter-spacing: 0;
  white-space: nowrap;
  cursor: pointer;
  transition: color 180ms ease, background 180ms ease, border-color 180ms ease, transform 180ms ease, box-shadow 180ms ease;
}

.btn:focus-visible {
  outline: 3px solid rgba(91, 33, 182, 0.28);
  outline-offset: 3px;
}

.btn:hover {
  transform: translateY(-1px);
}

.actions .btn {
  height: 42px;
  min-height: 42px;
  padding: 0 18px;
  border-radius: 14px;
  font-size: 15px;
  font-weight: 850;
}

.landing-page .btn-primary {
  color: #fff;
  background: var(--brand-gradient);
  box-shadow: 0 12px 26px rgba(91, 33, 182, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.28);
}

.landing-page .btn-primary:hover {
  color: #fff;
  background: var(--brand-gradient-hover);
  box-shadow: 0 16px 32px rgba(91, 33, 182, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.32);
}

.landing-page .btn-dark {
  color: #fff;
  background: var(--brand-gradient);
  box-shadow: 0 18px 40px rgba(91, 33, 182, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.3);
}

.landing-page .btn-dark:hover {
  color: #fff;
  background: var(--brand-gradient-hover);
  box-shadow: 0 22px 44px rgba(91, 33, 182, 0.34), inset 0 1px 0 rgba(255, 255, 255, 0.34);
}

.btn-ghost {
  color: #1d2433;
  background: #f3f4f8;
}

.actions .btn-ghost {
  color: #283044;
  background: rgba(248, 247, 252, 0.9);
  box-shadow: 0 8px 18px rgba(31, 36, 54, 0.05);
}

.btn-ghost:hover {
  color: var(--purple);
  background: #ebe9ff;
}

.hero {
  position: relative;
  min-height: 900px;
  padding: 138px 24px 72px;
  overflow: hidden;
  background:
    radial-gradient(ellipse at 28% 36%, rgba(183, 156, 255, 0.24), transparent 42%),
    radial-gradient(ellipse at 72% 42%, rgba(91, 33, 182, 0.16), transparent 46%),
    linear-gradient(128deg, #f5f2ff 0%, #fbfaff 52%, #fff7fd 100%);
}

.hero-inner {
  position: relative;
  z-index: 1;
  width: min(1360px, 100%);
  margin: 0 auto;
  text-align: center;
}

.hero h1 {
  margin: 0 auto;
  max-width: 760px;
  color: #171b2a;
  font-size: clamp(42px, 4.4vw, 58px);
  line-height: 1.12;
  font-weight: 950;
  letter-spacing: 0;
}

.hero h1 .highlight {
  color: transparent;
  background: linear-gradient(100deg, var(--purple) 0%, var(--purple-deep) 100%);
  -webkit-background-clip: text;
  background-clip: text;
  text-shadow: 0 14px 34px rgba(91, 33, 182, 0.2);
}

.hero-subtitle {
  margin: 22px auto 0;
  max-width: 690px;
  color: #344054;
  font-size: clamp(16px, 1.45vw, 19px);
  line-height: 1.65;
  font-weight: 600;
}

.hero-cta {
  display: flex;
  justify-content: center;
  gap: 14px;
  flex-wrap: wrap;
  margin-top: 34px;
}

.hero-cta .btn {
  min-width: 154px;
  height: 58px;
  border-radius: 13px;
  font-size: 18px;
}

.hero-preview {
  position: relative;
  margin: 54px auto 0;
  width: min(1360px, 100%);
  text-align: left;
}

.showcase-card {
  position: relative;
  overflow: visible;
  border: 0;
  border-radius: 0;
  background: transparent;
  transform: none;
}

.showcase-card img {
  display: block;
  width: 100%;
  height: auto;
  transform: none;
  filter: none;
  box-shadow: 0 32px 72px rgba(31, 36, 54, 0.13);
}

.section {
  padding: 108px 24px;
}

.section-inner {
  width: min(1180px, 100%);
  margin: 0 auto;
}

.section-head {
  max-width: 900px;
  margin: 0 auto 56px;
  text-align: center;
}

.section-kicker {
  color: var(--purple);
  font-size: 16px;
  font-weight: 950;
  margin-bottom: 16px;
}

.section-head h2 {
  margin: 0;
  color: #1d2433;
  font-size: clamp(32px, 3.5vw, 46px);
  line-height: 1.2;
  letter-spacing: 0;
  font-weight: 950;
}

.section p.lead {
  margin: 18px auto 0;
  max-width: 760px;
  color: #475467;
  font-size: 17px;
  line-height: 1.7;
  font-weight: 600;
}

.product-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px;
}

.product-card {
  position: relative;
  min-height: 382px;
  padding: 48px;
  overflow: hidden;
  border-radius: 12px;
  background: #f0efff;
  color: #151927;
}

.product-card.dark {
  background: #343749;
  color: #fff;
}

.product-card h3 {
  margin: 0;
  max-width: 500px;
  font-size: 28px;
  line-height: 1.22;
  letter-spacing: 0;
  font-weight: 950;
}

.product-card p {
  max-width: 520px;
  margin: 20px 0 0;
  color: currentColor;
  opacity: 0.82;
  font-size: 16px;
  line-height: 1.65;
  font-weight: 650;
}

.product-card .btn {
  position: absolute;
  left: 48px;
  bottom: 48px;
  border-radius: 0;
  padding: 15px 28px;
  background: var(--purple);
  color: #fff;
  box-shadow: none;
}

.card-lines {
  position: absolute;
  right: -42px;
  bottom: -54px;
  width: 300px;
  height: 220px;
  opacity: 0.9;
  pointer-events: none;
}

.card-lines::before,
.card-lines::after {
  content: "";
  position: absolute;
  border: 4px solid rgba(139, 92, 246, 0.72);
  border-radius: 22px;
  inset: 24px 12px 36px 60px;
}

.dark .card-lines::before,
.dark .card-lines::after {
  border-color: rgba(183, 156, 255, 0.88);
}

.card-lines::after {
  inset: 74px 74px -10px 4px;
  border-color: rgba(183, 156, 255, 0.78);
}

.model-band {
  padding: 118px 24px 110px;
  background: #fff;
}

.model-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  border: 1px solid #4cd964;
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}

.model-tile {
  min-height: 132px;
  padding: 26px;
  border-right: 1px solid rgba(109, 53, 255, 0.26);
  background: #f4fff8;
}

.model-tile:nth-child(2) {
  background: #f1efff;
  border-color: rgba(109, 53, 255, 0.42);
}

.model-tile:nth-child(3) {
  background: #f7f7fb;
}

.model-tile:nth-child(4) {
  background: #e8f8ff;
  border-color: rgba(32, 135, 255, 0.42);
}

.model-tile:nth-child(5) {
  background: #fff7ed;
  border-right: 0;
  border-color: rgba(255, 107, 53, 0.34);
}

.model-tile strong {
  display: block;
  margin-bottom: 22px;
  color: #0f7a35;
  font-size: 21px;
  font-weight: 950;
}

.model-tile:nth-child(2) strong {
  color: var(--purple);
}

.model-tile:nth-child(3) strong {
  color: #475467;
}

.model-tile:nth-child(4) strong {
  color: #0072b5;
}

.model-tile:nth-child(5) strong {
  color: #ea580c;
}

.model-tile span {
  display: block;
  color: #344054;
  line-height: 1.55;
  font-size: 15px;
  font-weight: 650;
}

.why {
  background: #fff;
  padding-top: 46px;
}

.why-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px;
}

.why-card {
  position: relative;
  min-height: 300px;
  padding: 48px;
  overflow: hidden;
  border: 1px solid rgba(31, 36, 54, 0.1);
  border-radius: 12px;
  background: #fbfbff;
}

.why-card.dark {
  color: #fff;
  background: #1f2230;
}

.why-card h3 {
  margin: 0;
  font-size: 28px;
  line-height: 1.18;
  letter-spacing: 0;
  font-weight: 950;
}

.why-card .metric {
  margin-top: 40px;
  font-size: clamp(40px, 5vw, 58px);
  line-height: 1;
  font-weight: 950;
  letter-spacing: 0;
  color: var(--purple);
}

.why-card.dark .metric {
  color: #fff;
}

.why-card p {
  max-width: 520px;
  margin: 18px 0 0;
  color: currentColor;
  opacity: 0.76;
  font-size: 16px;
  line-height: 1.7;
  font-weight: 650;
}

.steps {
  background:
    radial-gradient(circle at 80% 0%, rgba(109, 53, 255, 0.16), transparent 28rem),
    #f6f7fb;
}

.step-row {
  position: relative;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 22px;
}

.step-row::before {
  content: "";
  position: absolute;
  left: 9%;
  right: 9%;
  top: 64px;
  height: 2px;
  background: linear-gradient(90deg, rgba(91, 33, 182, 0), rgba(139, 92, 246, 0.36), rgba(183, 156, 255, 0.36), rgba(91, 33, 182, 0));
}

.step-card {
  position: relative;
  min-height: 270px;
  padding: 34px;
  overflow: hidden;
  border: 1px solid rgba(109, 53, 255, 0.1);
  border-radius: 18px;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.96), rgba(250, 250, 255, 0.92)),
    #fff;
  box-shadow: 0 22px 70px rgba(31, 36, 54, 0.09);
}

.step-card::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 4px;
  background: linear-gradient(90deg, var(--purple-deep), var(--purple), var(--purple-light));
}

.step-card::after {
  content: "";
  position: absolute;
  right: -42px;
  bottom: -48px;
  width: 150px;
  height: 150px;
  border: 1px solid rgba(91, 33, 182, 0.16);
  transform: rotate(18deg);
}

.step-head {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 28px;
}

.step-no {
  width: 52px;
  height: 52px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  color: #fff;
  background: var(--brand-gradient);
  box-shadow: 0 16px 34px rgba(91, 33, 182, 0.24);
  font-weight: 950;
  font-size: 18px;
}

.step-label {
  display: inline-flex;
  align-items: center;
  min-height: 30px;
  padding: 0 11px;
  border: 1px solid rgba(109, 53, 255, 0.16);
  border-radius: 999px;
  color: var(--purple);
  background: #f4f0ff;
  font-size: 12px;
  font-weight: 950;
  white-space: nowrap;
}

.step-card h3 {
  position: relative;
  z-index: 1;
  margin: 0;
  font-size: 25px;
  line-height: 1.22;
}

.step-card p {
  position: relative;
  z-index: 1;
  margin: 14px 0 0;
  color: #667085;
  line-height: 1.65;
  font-size: 16px;
  font-weight: 650;
}

.step-tags {
  position: relative;
  z-index: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 22px;
}

.step-tags span {
  display: inline-flex;
  align-items: center;
  min-height: 30px;
  padding: 0 10px;
  border-radius: 8px;
  color: #344054;
  background: #f3f4f8;
  font-size: 12px;
  font-weight: 900;
}

.cta {
  padding: 104px 24px;
  background:
    radial-gradient(ellipse at 20% 20%, rgba(183, 156, 255, 0.2), transparent 32rem),
    radial-gradient(ellipse at 76% 26%, rgba(91, 33, 182, 0.18), transparent 30rem),
    linear-gradient(128deg, #f5f2ff 0%, #fbfaff 52%, #fff 100%);
  text-align: center;
}

.cta h2 {
  margin: 0 auto;
  max-width: 760px;
  color: #171b2a;
  font-size: clamp(32px, 3.5vw, 46px);
  line-height: 1.2;
  font-weight: 950;
  letter-spacing: 0;
}

.cta p {
  max-width: 620px;
  margin: 18px auto 0;
  color: #475467;
  font-size: 18px;
  line-height: 1.65;
  font-weight: 650;
}

.cta-actions {
  display: flex;
  justify-content: center;
  gap: 14px;
  flex-wrap: wrap;
  margin-top: 36px;
}

.cta-actions .btn {
  height: 58px;
  min-width: 158px;
  border-radius: 13px;
}

.footer {
  padding: 34px 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  color: #667085;
  background: #fff;
  border-top: 1px solid rgba(31, 36, 54, 0.08);
  text-align: center;
  font-size: 14px;
  font-weight: 650;
  line-height: 1.45;
}

.footer a {
  color: inherit;
  text-decoration: none;
}

.footer a:hover,
.footer a:focus-visible {
  color: var(--purple);
  outline: none;
}

.reveal {
  opacity: 0;
  transform: translateY(22px);
  transition: opacity 0.58s ease, transform 0.58s ease;
}

.reveal.in {
  opacity: 1;
  transform: translateY(0);
}

@media (prefers-reduced-motion: reduce) {
  .landing-page,
  .landing-page * {
    scroll-behavior: auto;
    transition-duration: 1ms !important;
    animation-duration: 1ms !important;
  }

  .btn:hover {
    transform: none;
  }
}

@media (max-width: 980px) {
  .topbar-inner {
    width: calc(100% - 28px);
  }

  .nav {
    display: none;
  }

  .brand,
  .actions {
    min-width: auto;
  }

  .hero {
    min-height: auto;
    padding-top: 120px;
  }

  .hero-preview,
  .product-grid,
  .why-grid,
  .step-row {
    grid-template-columns: 1fr;
  }

  .model-strip {
    grid-template-columns: 1fr;
  }

  .model-tile {
    border-right: 0;
    border-bottom: 1px solid rgba(109, 53, 255, 0.18);
  }

  .model-tile:last-child {
    border-bottom: 0;
  }

  .product-card,
  .why-card {
    padding: 34px;
  }
}

@media (max-width: 640px) {
  .topbar {
    height: 64px;
  }

  .topbar-inner {
    gap: 12px;
  }

  .brand {
    font-size: 18px;
  }

  .brand-logo {
    width: 36px;
    height: 36px;
  }

  .actions .btn-ghost {
    display: none;
  }

  .actions {
    gap: 8px;
  }

  .lang-toggle {
    height: 40px;
    min-width: 44px;
    padding: 0 12px;
    font-size: 13px;
  }

  .btn {
    padding: 10px 14px;
    font-size: 14px;
  }

  .hero {
    padding: 104px 16px 54px;
  }

  .hero h1 {
    font-size: 42px;
  }

  .hero-subtitle {
    font-size: 17px;
  }

  .hero-cta .btn {
    width: 100%;
  }

  .hero-preview {
    margin-top: 48px;
  }

  .showcase-card img {
    width: 720px;
    max-width: none;
  }

  .section,
  .model-band,
  .cta {
    padding: 76px 16px;
  }

  .product-card {
    min-height: 360px;
  }

  .product-card .btn {
    left: 34px;
    bottom: 34px;
  }

  .section-head h2,
  .cta h2 {
    font-size: 34px;
  }

  .why-card .metric {
    font-size: 52px;
  }

  .step-row::before {
    display: none;
  }

  .step-card {
    min-height: auto;
  }

  .step-head {
    margin-bottom: 22px;
  }
}
</style>
