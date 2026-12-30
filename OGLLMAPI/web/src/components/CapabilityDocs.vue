<template>
  <section class="capability-docs" aria-label="模型能力文档">
    <aside class="capability-nav" aria-label="能力文档目录">
      <nav v-if="loading" class="capability-tree capability-tree-skeleton" aria-busy="true" aria-label="正在加载文档目录">
        <section v-for="group in 4" :key="group" class="capability-nav-group">
          <span class="cap-skeleton-line cap-skeleton-group"></span>
          <div class="capability-nav-children">
            <span v-for="item in 3" :key="item" class="cap-skeleton-line cap-skeleton-item"></span>
          </div>
        </section>
      </nav>
      <nav v-else-if="navGroups.length" class="capability-tree" aria-label="模型与协议目录">
        <section v-for="group in navGroups" :key="group.id" class="capability-nav-group">
          <button
            type="button"
            class="capability-group-trigger"
            :aria-expanded="isGroupExpanded(group.id)"
            @click="toggleGroup(group.id)"
          >
            <span>{{ group.label }}</span>
            <small>{{ group.countLabel }}</small>
            <span class="capability-chevron" :class="{ expanded: isGroupExpanded(group.id) }" aria-hidden="true"></span>
          </button>

          <div v-show="isGroupExpanded(group.id)" class="capability-nav-children">
            <button
              v-for="entry in group.entries"
              :key="entry.id"
              type="button"
              class="capability-nav-item"
              :class="{ active: isEntryActive(entry) }"
              :aria-current="isEntryActive(entry) ? 'page' : undefined"
              @click="openNavEntry(entry)"
            >
              <span class="capability-nav-marker"></span>
              <span class="capability-nav-copy">
                <b>{{ entry.label }}</b>
              </span>
            </button>
          </div>
        </section>
      </nav>

      <div v-else class="capability-empty-nav">
        当前 API Key 暂无已发布的模型能力文档。
      </div>
    </aside>

    <main v-if="loading" class="capability-content docs-skeleton-content" aria-busy="true" aria-label="正在加载模型能力文档">
      <div class="docs-skeleton">
        <span class="cap-skeleton-line cap-skeleton-breadcrumb"></span>
        <span class="cap-skeleton-line cap-skeleton-title"></span>
        <span class="cap-skeleton-line cap-skeleton-desc"></span>
        <div class="cap-skeleton-facts">
          <div v-for="fact in 3" :key="fact" class="cap-skeleton-fact">
            <span class="cap-skeleton-line cap-skeleton-fact-label"></span>
            <span class="cap-skeleton-line cap-skeleton-fact-value"></span>
          </div>
        </div>
        <div v-for="section in 2" :key="section" class="cap-skeleton-section">
          <span class="cap-skeleton-line cap-skeleton-heading"></span>
          <span class="cap-skeleton-line"></span>
          <span class="cap-skeleton-line"></span>
          <span class="cap-skeleton-line cap-skeleton-short"></span>
        </div>
      </div>
    </main>

    <main v-else-if="activeToolGuide" class="capability-content tool-guide-content">
      <nav class="doc-breadcrumb" aria-label="当前位置">
        <span>模型能力文档</span><i>/</i><span>工具接入</span><i>/</i><b>{{ activeToolGuide.label }}</b>
      </nav>

      <div class="capability-hero">
        <div>
          <h2>{{ activeToolGuide.title }}</h2>
          <p>{{ activeToolGuide.description }}</p>
        </div>
      </div>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">01</span><h3>接入信息</h3></div></div>
        <div class="tool-prep-grid">
          <div class="tool-prep-item">
            <span>API 地址 / Host</span>
            <div class="tool-copy-row">
              <code>{{ activeToolGuide.address }}</code>
              <button type="button" @click="copy(activeToolGuide.address)">复制</button>
            </div>
          </div>
          <div class="tool-prep-item">
            <span>API Key</span>
            <div class="tool-copy-row">
              <code>{{ maskedToolKey || '请先选择 API Key' }}</code>
              <button v-if="apiKey" type="button" @click="copy(apiKey)">复制</button>
            </div>
          </div>
          <div class="tool-prep-item">
            <span>接口协议</span>
            <div class="tool-prep-protocol">{{ activeToolGuide.protocol }}</div>
          </div>
        </div>
        <p class="doc-note">{{ activeToolGuide.addressNote }}</p>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">02</span><h3>配置步骤</h3></div></div>
        <ol class="tool-step-list">
          <li v-for="(step, index) in activeToolGuide.steps" :key="step.title" class="tool-step">
            <div class="tool-step-index">{{ index + 1 }}</div>
            <div class="tool-step-body">
              <h4>{{ step.title }}</h4>
              <p v-for="line in step.lines" :key="line">{{ line }}</p>
              <div v-if="step.links && step.links.length" class="tool-step-links">
                <a v-for="link in step.links" :key="link.url" :href="link.url" target="_blank" rel="noopener">{{ link.label }}</a>
              </div>
              <div v-if="step.figures && step.figures.length" class="tool-step-figures">
                <figure v-for="figure in step.figures" :key="figure.src" class="tool-step-figure">
                  <a :href="figure.src" target="_blank" rel="noopener">
                    <img :src="figure.src" :alt="figure.alt" loading="lazy" />
                  </a>
                  <figcaption v-if="figure.caption">{{ figure.caption }}</figcaption>
                </figure>
              </div>
            </div>
          </li>
        </ol>
      </section>

      <section v-if="activeToolGuide.notes && activeToolGuide.notes.length" class="doc-section">
        <div class="section-heading"><div><span class="section-index">03</span><h3>注意事项</h3></div></div>
        <ul class="tool-note-list">
          <li v-for="note in activeToolGuide.notes" :key="note">{{ note }}</li>
        </ul>
      </section>
    </main>

    <main v-else-if="selectedProtocol" class="capability-content protocol-document-content">
      <TextProtocolDocs
        embedded
        :base-origin="baseOrigin"
        :api-key="apiKey"
        :model-id="textProtocolModelId"
        :initial-protocol="selectedProtocol"
        :fixed-parameters="textProtocolFixedParameters"
      />
    </main>

    <main v-else-if="activeTextModel" class="capability-content text-model-content">
      <nav class="doc-breadcrumb" aria-label="当前位置">
        <span>模型能力文档</span><i>/</i><span>文本模型</span><i>/</i><b>{{ activeTextModelId }}</b>
      </nav>

      <div class="capability-hero">
        <div>
          <h2>{{ activeTextModelId }} · 文本模型接入文档</h2>
          <p>{{ textModelDescription }}</p>
        </div>
      </div>

      <section class="doc-section sku-section">
        <div class="section-heading"><div><span class="section-index">01</span><h3>公开模型与调用信息</h3></div></div>
        <div class="sku-facts text-sku-facts">
          <div><span>请求 model</span><code>{{ activeTextModelId }}</code></div>
          <div><span>请求格式</span><b>{{ textModelProtocolSummary }}</b></div>
          <div><span>公开计费</span><b>{{ pricingSummary(activeTextModel) }}</b></div>
        </div>
      </section>

      <section class="doc-section text-protocol-wrapper">
        <div class="section-heading">
          <div><span class="section-index">02</span><h3>选择协议并复制示例</h3></div>
        </div>
        <div class="text-protocol-switch" role="tablist" aria-label="文本模型协议">
          <button
            v-for="protocol in textModelProtocols"
            :key="protocol.id"
            type="button"
            :class="{ active: textModelProtocol === protocol.id }"
            @click="textModelProtocol = protocol.id"
          >
            <span class="format-dot" :style="{ background: protocol.color }"></span>
            {{ protocol.label }}
          </button>
        </div>
        <TextProtocolDocs
          embedded
          :base-origin="baseOrigin"
          :api-key="apiKey"
          :model-id="activeTextModelId"
          :initial-protocol="textModelProtocol"
          :fixed-parameters="activeTextFixedParameters"
        />
      </section>
    </main>

    <main v-else-if="activeSyncDocument && activeModel" class="capability-content">
      <nav class="doc-breadcrumb" aria-label="当前位置">
        <span>模型能力文档</span><i>/</i><span>{{ activeDocument.meta.groupLabel }}</span><i>/</i><b>{{ activeModelId }}</b>
      </nav>

      <div class="capability-hero">
        <div>
          <h2>{{ activeModelId }} · {{ activeDocument.meta.title }}接入文档</h2>
          <p>{{ activeDocument.meta.description }}</p>
        </div>
      </div>

      <section class="doc-section sku-section">
        <div class="section-heading"><div><span class="section-index">01</span><h3>公开模型与调用信息</h3></div></div>
        <div class="sku-facts">
          <div><span>请求 model</span><code>{{ activeModelId }}</code></div>
          <div><span>接口地址</span><b>{{ syncEndpointPath }}</b></div>
          <div><span>公开计费</span><b>{{ pricingSummary(activeModel) }}</b></div>
        </div>
        <p v-if="activeDocument.meta.syncNote" class="doc-note">{{ activeDocument.meta.syncNote }}</p>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">02</span><h3>接口地址与请求头</h3></div></div>
        <div class="endpoint-row">
          <span>POST</span><code>{{ syncEndpointUrl }}</code>
        </div>
        <div class="table-wrap">
          <table class="doc-table">
            <thead><tr><th>请求头</th><th>值</th><th>说明</th></tr></thead>
            <tbody>
              <tr><td><code>Content-Type</code></td><td><code>application/json</code></td><td>请求体使用 JSON 编码。</td></tr>
              <tr><td><code>Authorization</code></td><td><code>Bearer {{ apiKey || 'YOUR_API_KEY' }}</code></td><td>在平台“API 密钥”中创建的访问密钥。</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">03</span><h3>调用方式</h3></div></div>
        <div class="language-tabs" role="tablist" aria-label="同步接口示例语言">
          <button v-for="language in languages" :key="language.value" type="button" :class="{ active: syncCodeLanguage === language.value }" @click="syncCodeLanguage = language.value">{{ language.label }}</button>
        </div>
        <div class="code-panel">
          <div class="code-panel-head"><span>{{ languageTitle(syncCodeLanguage) }} · {{ activeDocument.meta.title }}</span><button type="button" @click="copy(syncCodeExample)">复制代码</button></div>
          <pre><code>{{ syncCodeExample }}</code></pre>
        </div>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">04</span><h3>请求字段</h3></div></div>
        <div class="table-wrap">
          <table class="doc-table request-table">
            <thead><tr><th>字段</th><th>类型</th><th>状态</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in syncRequestRows" :key="`${field.kind}-${field.name}`" :class="`parameter-${field.kind}`">
                <td><code>{{ field.name }}</code></td>
                <td>{{ field.type }}</td>
                <td><span class="field-status" :class="field.kind">{{ field.label }}</span></td>
                <td>{{ field.description }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="doc-note">请求只需要使用平台 API Key 和公开模型 ID；平台会在内部选择可用渠道并完成必要的协议适配。</p>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">05</span><h3>响应字段</h3></div></div>
        <div class="code-panel compact"><pre><code>{{ syncResponseExample }}</code></pre></div>
        <div class="table-wrap">
          <table class="doc-table response-table">
            <thead><tr><th>字段</th><th>类型</th><th>状态</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in syncResponseRows" :key="field.name">
                <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td><span class="field-status returned">{{ field.label }}</span></td><td>{{ field.description }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </main>

    <main v-else-if="activeAsyncDocument && activeModel" class="capability-content">
      <nav class="doc-breadcrumb" aria-label="当前位置">
        <span>模型能力文档</span><i>/</i><span>已发布模型</span><i>/</i><b>{{ activeModelId }}</b>
      </nav>

      <div class="capability-hero">
        <div>
          <h2>{{ activeModelId }} · {{ activeDocument.meta.title }}</h2>
          <p>{{ activeDocument.meta.description }}</p>
        </div>
      </div>

      <section class="doc-section sku-section">
        <div class="section-heading"><div><span class="section-index">01</span><h3>公开模型与规格</h3></div></div>
        <div class="sku-facts">
          <div><span>请求 model</span><code>{{ activeModelId }}</code></div>
          <div><span>固定规格</span><b>{{ fixedSpecification }}</b></div>
          <div><span>公开计费</span><b>{{ pricingSummary(activeModel) }}</b></div>
        </div>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">02</span><h3>接口地址与请求头</h3></div></div>
        <div class="endpoint-row">
          <span>POST</span><code>{{ baseOrigin }}/v1/responses</code>
        </div>
        <div class="table-wrap">
          <table class="doc-table">
            <thead><tr><th>请求头</th><th>值</th><th>说明</th></tr></thead>
            <tbody>
              <tr><td><code>Content-Type</code></td><td><code>application/json</code></td><td>JSON 请求体。</td></tr>
              <tr><td><code>Authorization</code></td><td><code>Bearer {{ apiKey || 'YOUR_API_KEY' }}</code></td><td>在“API 密钥”中创建的平台密钥。</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">03</span><h3>创建任务 · 调用方式</h3></div></div>
        <div class="language-tabs" role="tablist" aria-label="创建任务示例语言">
          <button v-for="language in languages" :key="language.value" type="button" :class="{ active: createCodeLanguage === language.value }" @click="createCodeLanguage = language.value">{{ language.label }}</button>
        </div>
        <div class="code-panel">
          <div class="code-panel-head"><span>{{ languageTitle(createCodeLanguage) }} · 创建任务</span><button type="button" @click="copy(createCodeExample)">复制代码</button></div>
          <pre><code>{{ createCodeExample }}</code></pre>
        </div>
        <p class="doc-note">提交成功表示平台已接单并写入任务队列，不代表上游已经受理或生成完成。请保存返回的 <code>task_id</code>，再通过查询接口获取最终状态和结果。</p>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">04</span><h3>创建任务 · 请求字段</h3></div></div>
        <div class="table-wrap">
          <table class="doc-table request-table">
            <thead><tr><th>字段</th><th>类型</th><th>状态</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in requestRows" :key="`${field.kind}-${field.name}`" :class="`parameter-${field.kind}`">
                <td><code>{{ field.name }}</code></td>
                <td>{{ field.type }}</td>
                <td><span class="field-status" :class="field.kind">{{ field.label }}</span></td>
                <td>{{ field.description }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="doc-note">所有字段均位于 JSON 请求体顶层。“固定规格”可省略，平台会补齐；传入冲突值将返回 HTTP 400。“可传”字段不改变当前 SKU 定价；“需独立 SKU”字段在当前模型不能传入。</p>
      </section>

      <section class="doc-section">
        <div class="section-heading"><div><span class="section-index">05</span><h3>创建任务 · 响应字段</h3></div></div>
        <div class="code-panel compact"><pre><code>{{ submitResponseExample }}</code></pre></div>
        <div class="table-wrap">
          <table class="doc-table response-table">
            <thead><tr><th>字段</th><th>类型</th><th>状态</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in submitResponseRows" :key="field.name">
                <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td><span class="field-status returned">{{ field.label }}</span></td><td>{{ field.description }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="doc-section task-query-section">
        <div class="section-heading"><div><span class="section-index">06</span><h3>查询任务</h3></div></div>
        <h4>调用方式 · 查询任务</h4>
        <div class="endpoint-row compact-endpoint"><span>GET</span><code>{{ baseOrigin }}/v1/tasks/{task_id}</code></div>
        <div class="language-tabs" role="tablist" aria-label="查询任务示例语言">
          <button v-for="language in languages" :key="language.value" type="button" :class="{ active: queryCodeLanguage === language.value }" @click="queryCodeLanguage = language.value">{{ language.label }}</button>
        </div>
        <div class="code-panel">
          <div class="code-panel-head"><span>{{ languageTitle(queryCodeLanguage) }} · 查询任务</span><button type="button" @click="copy(queryCodeExample)">复制代码</button></div>
          <pre><code>{{ queryCodeExample }}</code></pre>
        </div>
        <p class="doc-note">当返回 <code>status=success</code> 时读取 <code>task.result_url</code>。默认结果为上游外链，可能过期，请调用方及时下载保存；历史 <code>/videos/</code> 平台缓存路径才需要拼接当前 API Host。</p>
        <h4>请求字段</h4>
        <div class="table-wrap">
          <table class="doc-table response-table">
            <thead><tr><th>字段</th><th>类型</th><th>状态</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in queryRequestFields" :key="field.name">
                <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td><span class="field-status required">{{ field.label }}</span></td><td>{{ field.description }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <h4>响应字段</h4>
        <div class="code-panel compact"><pre><code>{{ taskResponseExample }}</code></pre></div>
        <div class="table-wrap">
          <table class="doc-table response-table">
            <thead><tr><th>字段</th><th>类型</th><th>状态</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in taskResponseRows" :key="field.name">
                <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td><span class="field-status returned">{{ field.label }}</span></td><td>{{ field.description }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="doc-note">以上是平台保证的统一任务结果；上游任务 ID、原始回包与渠道积分不会作为公开字段返回。</p>
      </section>
    </main>

    <main v-else-if="loadError && !documents.length && !textModels.length" class="capability-no-model docs-load-error">
      <div class="capability-nav-kicker">加载失败</div>
      <h2>模型能力文档加载失败</h2>
      <p>{{ loadError }}</p>
      <button type="button" class="docs-retry-btn" @click="emit('retry')">重新加载</button>
    </main>

    <main v-else-if="documents.length" class="capability-no-model">
      <div class="capability-nav-kicker">模型能力文档</div>
      <h2>选择一个调用方式</h2>
      <p>文本模型可按 OpenAI、Claude 或 Gemini 请求格式接入；图片和视频模型请先在左侧展开分类，再选择一个已发布模型查看完整契约。</p>
    </main>

    <main v-else class="capability-no-model">
      <h2>暂无可查看的模型能力文档</h2>
      <p>发布具有明确调用契约的模型后，对应文档会自动出现在这里。</p>
    </main>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import TextProtocolDocs from './TextProtocolDocs.vue'

const props = defineProps({
  models: { type: Array, default: () => [] },
  baseOrigin: { type: String, required: true },
  apiKey: { type: String, default: '' },
  initialModelId: { type: String, default: '' },
  loading: { type: Boolean, default: false },
  loadError: { type: String, default: '' },
})

const emit = defineEmits(['retry'])

const CAPABILITY_META = {
  openai_embedding: {
    title: '向量生成',
    description: '使用平台统一的 OpenAI 兼容 Embeddings 接口调用向量模型。用户只需要传平台 API Key、公开 model 与 input，平台内部负责渠道路由。',
    group: 'embedding',
    groupLabel: '向量模型',
    mode: 'sync',
    endpoint: '/v1/embeddings',
    requestFields: [
      { name: 'model', type: 'string', required: true, description: '使用已发布的对外模型 ID，不是上游模型名。' },
      { name: 'input', type: 'string | array<string>', required: true, description: '需要向量化的文本；可传单条字符串或字符串数组。' },
      { name: 'dimensions', type: 'integer', required: false, description: '可选输出维度；仅当当前模型支持时生效。' },
      { name: 'encoding_format', type: 'string', required: false, description: '向量编码格式，通常为 float 或 base64。' },
      { name: 'user', type: 'string', required: false, description: '终端用户标识，可用于审计或风控。' },
    ],
    responseFields: [
      { name: 'object', type: 'string', description: '固定为 list。' },
      { name: 'data[].embedding', type: 'array<number>', description: '模型返回的向量数组。' },
      { name: 'data[].index', type: 'integer', description: '对应输入数组中的位置。' },
      { name: 'model', type: 'string', description: '本次使用的对外发布模型 ID。' },
      { name: 'usage.prompt_tokens', type: 'integer', description: '输入消耗 token 数。' },
      { name: 'usage.total_tokens', type: 'integer', description: '总消耗 token 数。' },
    ],
  },
  openai_image: {
    title: '图像生成',
    description: '使用平台统一的 OpenAI 兼容 Images Generation 接口调用图片模型。用户面对固定平台地址，供应商差异由平台内部适配。',
    group: 'image',
    groupLabel: '图片模型',
    mode: 'sync',
    endpoint: '/v1/images/generations',
    requestFields: [
      { name: 'model', type: 'string', required: true, description: '使用已发布的对外模型 ID，不是上游模型名。' },
      { name: 'prompt', type: 'string', required: true, description: '图片生成提示词。' },
      { name: 'n', type: 'integer', required: false, description: '生成图片数量；平台当前按单张稳定结算，默认 1。' },
      { name: 'size', type: 'string', required: false, description: '期望图片尺寸，例如 1024x1024；不支持的模型会由平台按契约处理。' },
      { name: 'response_format', type: 'string', required: false, description: '返回格式，通常为 url 或 b64_json。' },
      { name: 'watermark', type: 'boolean', required: false, description: '是否请求带水印结果；不同模型可能忽略该字段。' },
      { name: 'user', type: 'string', required: false, description: '终端用户标识，可用于审计或风控。' },
    ],
    responseFields: [
      { name: 'created', type: 'integer', description: '结果创建时间戳。' },
      { name: 'data[].url', type: 'string', description: '生成图片 URL；当请求 base64 返回时可能为空。' },
      { name: 'data[].b64_json', type: 'string', description: 'Base64 图片内容；当返回 URL 时可能为空。' },
      { name: 'usage', type: 'object', description: '若上游返回用量，平台会透传用于审计。' },
    ],
  },
  openai_rerank: {
    title: '文档重排序',
    description: '使用平台统一的 Rerank 接口对候选文档按与查询的相关性重新排序。兼容 Cohere / Jina 请求格式，平台内部完成渠道路由与上游透传。',
    group: 'rerank',
    groupLabel: '重排序模型',
    mode: 'sync',
    endpoint: '/v1/rerank',
    requestFields: [
      { name: 'model', type: 'string', required: true, description: '使用已发布的对外模型 ID，不是上游模型名。' },
      { name: 'query', type: 'string', required: true, description: '用于比较的查询文本。' },
      { name: 'documents', type: 'array<string>', required: true, description: '需要重新排序的候选文档列表。' },
      { name: 'top_n', type: 'integer', required: false, description: '只返回相关性最高的前 N 条结果。' },
      { name: 'return_documents', type: 'boolean', required: false, description: '是否在结果中返回文档内容。' },
    ],
    responseFields: [
      { name: 'id', type: 'string', description: '上游返回的结果 ID（部分上游可能不返回）。' },
      { name: 'results[].index', type: 'integer', description: '候选文档在请求数组中的原始下标。' },
      { name: 'results[].relevance_score', type: 'number', description: '查询与文档的相关性分数，越高越相关。' },
      { name: 'results[].document', type: 'object', description: '当 return_documents=true 时返回对应的文档内容。' },
      { name: 'usage', type: 'object', description: '若上游返回用量，平台会透传用于审计。' },
    ],
  },
  kling_text2image: {
    title: '异步图像任务',
    description: 'Kling 原厂图片生成为长耗时任务；通过平台统一 Responses 接口提交图片任务，再用 task_id 查询结果。',
    group: 'image',
    groupLabel: '图片模型',
    mode: 'async',
    endpoint: '/v1/responses',
  },
  vidu_text2video: {
    title: '文生视频',
    description: '通过文本提示创建异步视频任务。分辨率由发布 SKU 固定，时长由用户在已声明范围内选择并按秒结算。',
    group: 'video',
    groupLabel: '视频模型',
    mode: 'async',
  },
  vidu_text2image: {
    title: '文生图 / 参考生图',
    description: '通过文本提示生成图片，也可附加参考图片。清晰度由发布 SKU 固定，按次结算。',
    group: 'image',
    groupLabel: '图片模型',
    mode: 'async',
  },
  vidu_img2video: {
    title: '图生视频',
    description: '使用参考图片和提示词创建异步视频任务。分辨率由发布模型固定，时长由用户在已声明范围内选择并按秒结算。',
    group: 'video',
    groupLabel: '视频模型',
    mode: 'async',
  },
  dmx_responses_image: {
    title: '异步图像任务',
    description: '通过平台统一 Responses 接口提交异步图像任务，再用 task_id 查询结果；适用于 DMX/Wan/Seedream 等长耗时图片模型。',
    group: 'image',
    groupLabel: '图片模型',
    mode: 'async',
    endpoint: '/v1/responses',
  },
  responses_media: {
    title: '异步媒体任务',
    description: '通过平台统一 Responses 接口提交媒体任务，再用任务 ID 查询结果。平台内部完成渠道路由与协议适配。',
    group: 'video',
    groupLabel: '视频模型',
    mode: 'async',
  },
}

const languages = [
  { value: 'curl', label: 'cURL' },
  { value: 'ts', label: 'TypeScript' },
  { value: 'python', label: 'Python' },
  { value: 'java', label: 'Java' },
]

const TEXT_PROTOCOLS = [
  { id: 'openai', label: 'OpenAI 请求格式', detail: 'Chat Completions', color: '#059669' },
  { id: 'anthropic', label: 'Claude 请求格式', detail: 'Messages', color: '#c2410c' },
  { id: 'gemini', label: 'Gemini 请求格式', detail: 'generateContent', color: '#2563eb' },
]

const selectedTool = ref('')

const toolGuides = computed(() => {
  const host = props.baseOrigin
  return [
    {
      id: 'zcode',
      label: 'ZCode 客户端',
      title: 'ZCode 客户端接入',
      description: '在 ZCode 桌面客户端中添加自定义供应商，即可通过本平台的 OpenAI 兼容接口调用模型市场中的对话模型。',
      address: `${host}/v1`,
      protocol: 'OpenAI 兼容 · Chat Completions',
      addressNote: 'ZCode 的 Base URL 需要包含 /v1；API Key 与页面右上角选择的平台密钥一致。',
      steps: [
        {
          title: '下载并安装 ZCode 客户端',
          lines: ['从官网下载并安装 ZCode 客户端，打开后使用自己的账号登录。'],
          links: [{ label: '下载 ZCode 客户端', url: 'https://zcode.z.ai/cn' }],
        },
        {
          title: '添加自定义供应商',
          lines: ['打开客户端设置，进入「模型设置」。', '点击「+ 添加供应商」，选择「创建自定义供应商」。'],
        },
        {
          title: '填写供应商地址与密钥',
          lines: [`Base URL 填写 ${host}/v1，API 格式选择 Chat Completions。`, 'API Key 填写页面右上角选择的平台密钥。'],
        },
        {
          title: '添加并启用对话模型',
          lines: ['在「模型列表」点击「添加模型」，模型 ID 填写模型市场中的对外模型 ID（如 deepseek-flash）。', '返回工作室，在输入框底部切换到该供应商下的模型，即可开始对话。'],
        },
      ],
      notes: [
        `Base URL 必须带 /v1，例如 ${host}/v1；这里填写的是本平台 API Key，不需要填写任何上游供应商的密钥。`,
        '如果客户端会在地址后自动追加 /v1，请改为填写站点根地址，避免出现 /v1/v1/... 的重复路径。',
      ],
    },
    {
      id: 'cc-switch',
      label: 'CC Switch / Claude',
      title: 'CC Switch + Claude 桌面端接入',
      description: '通过 CC Switch 把 Claude 桌面端的模型请求路由到本平台：使用 Anthropic Messages 原生格式，并把 Sonnet / Opus / Fable / Haiku 角色映射到平台模型。',
      address: host,
      protocol: 'Anthropic · Messages（原生）',
      addressNote: 'CC Switch 的「请求地址」填写站点根地址，不要带 /v1 或 /v1/messages。',
      steps: [
        {
          title: '安装 CC Switch 与 Claude 桌面端',
          lines: ['分别下载并安装 CC Switch 与 Claude 桌面端。'],
          links: [
            { label: '下载 CC Switch', url: 'https://ccswitch.io/zh/' },
            { label: '下载 Claude 桌面端', url: 'https://claude.com/download' },
          ],
        },
        {
          title: '在 CC Switch 中添加供应商',
          lines: ['打开 CC Switch 首页，点击右上角的「+」新建供应商。'],
        },
        {
          title: '填写供应商信息与请求地址',
          lines: ['按需填写供应商名称、备注和官网链接；API Key 填写平台密钥。', `请求地址填写 ${host}，不要以斜杠结尾；接入方式选择「模型映射」。`],
        },
        {
          title: '选择上游格式并配置模型映射',
          lines: ['上游格式选择「Anthropic Messages（原生）」。', '点击「获取模型列表」拉取平台已发布的模型，或手动为 Sonnet / Opus / Fable / Haiku 填写实际请求模型。', 'Claude 桌面端只接受 claude-sonnet-* / claude-opus-* / claude-haiku-* 等角色 ID，模型映射负责把角色转换为平台模型。'],
        },
        {
          title: '切换渠道并测试连通性',
          lines: ['保存后回到 CC Switch 首页，点击该供应商的「使用中」把路由切换过去。', '点击列表中的测试按钮，确认连通性正常。'],
        },
        {
          title: '重启客户端并验证模型',
          lines: ['重启 CC Switch 与 Claude 桌面端。', '打开 Claude 后即可在模型列表中看到已加载的平台模型。'],
        },
      ],
      notes: [
        'Claude 桌面端不接受任意模型名，因此必须先通过「模型映射」把 Claude 的模型角色映射到平台模型。',
        '修改供应商或模型映射后，需要重启 CC Switch 与 Claude 桌面端才会生效。',
      ],
    },
  ]
})

const activeToolGuide = computed(() => toolGuides.value.find(tool => tool.id === selectedTool.value) || null)

const maskedToolKey = computed(() => {
  const key = props.apiKey
  if (!key) return ''
  return key.length > 18 ? `${key.slice(0, 14)}...${key.slice(-4)}` : key
})

function isEntryActive(entry) {
  if (entry.kind === 'tool') return selectedTool.value === entry.toolId
  if (entry.kind === 'protocol') return !selectedTool.value && selectedProtocol.value === entry.protocol
  return !selectedTool.value && selectedModelId.value === entry.modelId
}

function openNavEntry(entry) {
  if (entry.kind === 'tool') openToolGuide(entry.toolId)
  else if (entry.kind === 'protocol') openProtocolDocs(entry.protocol)
  else selectModel(entry.modelId)
}

function openToolGuide(toolId) {
  if (!toolGuides.value.some(tool => tool.id === toolId)) return
  selectedTool.value = toolId
  selectedProtocol.value = ''
  selectedModelId.value = ''
  expandedGroups.value = { ...expandedGroups.value, tools: true }
}

function modelPublicId(model) {
  return String(model?.id || model?.model_name || model?.name || model?.model || model?.slug || '').trim()
}

const selectedModelId = ref('')
const selectedProtocol = ref('')
const textModelProtocol = ref('openai')
const createCodeLanguage = ref('curl')
const queryCodeLanguage = ref('curl')
const syncCodeLanguage = ref('curl')
const expandedGroups = ref({ tools: true, text: true, text_protocol: true, embedding: true, rerank: true, image: true, video: true })

function resolveCapabilityProfile(model) {
  const contract = model?.capabilities?.parameter_contract || {}
  const explicitProfile = String(model?.protocol_profile || model?.contract_profile || contract?.profile || '')
  if (explicitProfile.includes('dmx_responses_image')) return 'dmx_responses_image'
  if (CAPABILITY_META[explicitProfile]) return explicitProfile

  const modelId = [
    modelPublicId(model),
    model?.id,
    model?.model_name,
    model?.name,
    model?.display_name,
    model?.model,
    model?.slug,
  ].filter(Boolean).join(' ').toLowerCase()
  const category = String(model?.category || '').toLowerCase()
  const endpoint = String(contract?.api_reference?.endpoint || contract?.endpoint || '').toLowerCase()
  const requestPath = String(contract?.api_reference?.request_path || '').toLowerCase()
  const endpointType = String(model?.endpoint_type || '').toLowerCase()
  if (
    category === 'rerank' ||
    endpointType === 'rerank' ||
    requestPath.includes('/v1/rerank') ||
    explicitProfile.includes('rerank')
  ) {
    return 'openai_rerank'
  }
  if (category === 'embedding' || endpointType === 'embeddings' || requestPath.includes('/v1/embeddings')) {
    return 'openai_embedding'
  }
  if (
    explicitProfile.includes('openai_image') ||
    endpointType === 'images_generations' ||
    requestPath.includes('/v1/images/generations') ||
    modelId.includes('gpt-image') ||
    modelId.includes('dall-e') ||
    modelId.includes('imagen')
  ) {
    return 'openai_image'
  }
  if (explicitProfile.includes('kling_text2image')) return 'kling_text2image'
  if (explicitProfile.includes('responses_media')) return 'responses_media'
  const looksLikeMedia = category === 'image' || category === 'video' || endpoint.includes('/v1/responses')
  const looksLikeVidu = modelId.includes('vidu') || explicitProfile.includes('vidu') || (looksLikeMedia && endpoint.includes('/v1/responses'))

  if (!looksLikeVidu) return explicitProfile
  if (modelId.includes('img2video') || modelId.includes('image2video') || modelId.includes('i2v')) {
    return 'vidu_img2video'
  }
  if (category === 'video' || modelId.includes('video') || modelId.includes('tovideo') || modelId.includes('texttovideo') || modelId.includes('text2video') || modelId.includes('t2v') || modelId.includes('viduq3')) {
    return 'vidu_text2video'
  }
  if (category === 'image' || modelId.includes('image') || modelId.includes('img') || modelId.includes('texttoimage') || modelId.includes('text2image') || modelId.includes('viduq2')) {
    return 'vidu_text2image'
  }

  return explicitProfile
}

function isCallableDocsModel(model = {}) {
  if (model?.key_available || model?.docs_source === 'key') return true
  if (model?.is_published === false) return false
  if (model?.status === 'unavailable') return false
  if (Number(model?.provider_count) === 0) return false
  if (Array.isArray(model?.providers) && model.providers.length === 0) return false
  if (Array.isArray(model?.channels) && model.channels.length) {
    return model.channels.some(channel => channel?.is_active !== false && channel?.status !== 'down')
  }
  return true
}

const documents = computed(() => {
  return props.models
    .filter(isCallableDocsModel)
    .map(model => {
      const profile = resolveCapabilityProfile(model)
      return {
        model,
        profile,
        meta: CAPABILITY_META[profile],
        reference: model?.capabilities?.parameter_contract?.api_reference,
      }
    })
    .filter(document => document.meta)
    .sort((left, right) => modelPublicId(left.model).localeCompare(modelPublicId(right.model)))
})

function isTextModel(model) {
  const profile = resolveCapabilityProfile(model)
  if (CAPABILITY_META[profile]) return false

  const modelId = [
    modelPublicId(model),
    model?.id,
    model?.model_name,
    model?.name,
    model?.display_name,
    model?.model,
    model?.slug,
  ].filter(Boolean).join(' ').toLowerCase()
  const category = String(model?.category || 'chat').toLowerCase()
  const endpoint = String(model?.endpoint_type || '').toLowerCase()
  const contract = model?.capabilities?.parameter_contract || {}
  const apiEndpoint = String(contract?.api_reference?.endpoint || contract?.endpoint || '').toLowerCase()

  if (['embedding', 'image', 'video', 'audio', 'tts', 'rerank', 'transcribe', 'transcription'].includes(category)) return false
  if (['embeddings', 'images_generations', 'responses', 'audio_speech', 'audio_transcriptions', 'rerank'].includes(endpoint)) return false
  if (apiEndpoint.includes('/v1/responses')) return false
  if (
    modelId.includes('vidu') ||
    modelId.includes('tovideo') ||
    modelId.includes('texttovideo') ||
    modelId.includes('text2video') ||
    modelId.includes('image2video') ||
    modelId.includes('img2video') ||
    modelId.includes('texttoimage') ||
    modelId.includes('text2image')
  ) return false

  return category === 'chat' || category === 'text' || endpoint === 'chat_completions' || !endpoint
}

const textModels = computed(() => props.models
  .filter(isCallableDocsModel)
  .filter(model => modelPublicId(model) && isTextModel(model))
  .sort((left, right) => modelPublicId(left).localeCompare(modelPublicId(right)))
)

function textFormatsForModel(model) {
  const declared = Array.isArray(model?.supported_formats)
    ? model.supported_formats.filter(format => TEXT_PROTOCOLS.some(protocol => protocol.id === format))
    : []
  return declared.length ? declared : TEXT_PROTOCOLS.map(protocol => protocol.id)
}

function documentGroup(document) {
  if (document?.meta?.group) return document.meta.group
  const category = String(document?.model?.category || '').toLowerCase()
  const profile = String(document?.profile || '').toLowerCase()
  if (category === 'embedding' || profile.includes('embedding')) return 'embedding'
  if (category === 'rerank' || profile.includes('rerank')) return 'rerank'
  if (category === 'image' || profile.includes('image')) return 'image'
  return 'video'
}

const navGroups = computed(() => {
  const textModelEntries = textModels.value.map(model => {
    const id = modelPublicId(model)
    return {
      id: `text-model:${id}`,
      kind: 'model',
      modelId: id,
      model,
      label: id,
      detail: '已发布文本模型',
    }
  })

  const groups = [
    {
      id: 'tools',
      label: '工具接入',
      countLabel: `${toolGuides.value.length} 个客户端`,
      entries: toolGuides.value.map(tool => ({
        id: `tool:${tool.id}`,
        kind: 'tool',
        toolId: tool.id,
        label: tool.label,
        detail: tool.protocol,
      })),
    },
  ]

  if (textModelEntries.length) {
    groups.push({
      id: 'text',
      label: '文本模型',
      countLabel: `${textModelEntries.length} 个模型`,
      entries: textModelEntries,
    })
  }

  for (const [id, label] of [['embedding', '向量模型'], ['rerank', '重排序模型'], ['image', '图片模型'], ['video', '视频模型']]) {
    const entries = documents.value
      .filter(document => documentGroup(document) === id)
      .map(document => {
        const modelId = modelPublicId(document.model)
        return {
          id: `model:${modelId}`,
          kind: 'model',
          modelId,
          model: document.model,
          label: modelId,
          detail: document.meta.title,
        }
      })
    if (entries.length) groups.push({ id, label, countLabel: `${entries.length} 个模型`, entries })
  }

  return groups
})

watch(navGroups, groups => {
  const next = { ...expandedGroups.value }
  for (const group of groups) {
    if (group.entries?.length) next[group.id] = true
  }
  expandedGroups.value = next
}, { immediate: true })

function isGroupExpanded(groupId) {
  return Boolean(expandedGroups.value[groupId])
}

function toggleGroup(groupId) {
  expandedGroups.value = {
    ...expandedGroups.value,
    [groupId]: !isGroupExpanded(groupId),
  }
}

function selectModel(modelId) {
  if (!modelId) return
  selectedModelId.value = modelId
  selectedProtocol.value = ''
  selectedTool.value = ''
  const document = documents.value.find(item => modelPublicId(item.model) === modelId)
  const groupId = document ? documentGroup(document) : 'text'
  expandedGroups.value = { ...expandedGroups.value, [groupId]: true }
}

function openProtocolDocs(protocol) {
  if (!TEXT_PROTOCOLS.some(item => item.id === protocol)) return
  selectedProtocol.value = protocol
  selectedModelId.value = ''
  selectedTool.value = ''
  expandedGroups.value = { ...expandedGroups.value, text_protocol: true }
}

watch(() => props.initialModelId, modelId => {
  if (!modelId) return
  if (props.models.some(model => modelPublicId(model) === modelId)) selectModel(modelId)
}, { immediate: true })

watch([documents, textModels], ([documentValues, textModelValues]) => {
  if (!selectedModelId.value && props.initialModelId) {
    const hasInitialDocument = documentValues.some(document => modelPublicId(document.model) === props.initialModelId)
    const hasInitialTextModel = textModelValues.some(model => modelPublicId(model) === props.initialModelId)
    if (hasInitialDocument || hasInitialTextModel) {
      selectModel(props.initialModelId)
      return
    }
  }
  const hasDocument = documentValues.some(document => modelPublicId(document.model) === selectedModelId.value)
  const hasTextModel = textModelValues.some(model => modelPublicId(model) === selectedModelId.value)
  if (!hasDocument && !hasTextModel) {
    if (selectedProtocol.value || selectedTool.value) return
    const fallbackModelId = modelPublicId(textModelValues[0]) || modelPublicId(documentValues[0]?.model)
    if (fallbackModelId) selectModel(fallbackModelId)
    else selectedModelId.value = ''
  }
}, { immediate: true })

const activeDocument = computed(() => documents.value.find(document => modelPublicId(document.model) === selectedModelId.value) || null)
const activeSyncDocument = computed(() => activeDocument.value?.meta?.mode === 'sync' ? activeDocument.value : null)
const activeAsyncDocument = computed(() => activeDocument.value?.meta?.mode !== 'sync' ? activeDocument.value : null)
const activeModel = computed(() => activeDocument.value?.model || null)
const activeModelId = computed(() => modelPublicId(activeModel.value))
const activeTextModel = computed(() => textModels.value.find(model => modelPublicId(model) === selectedModelId.value) || null)
const activeTextFixedParameters = computed(() => activeTextModel.value?.capabilities?.parameter_contract?.fixed_parameters || null)
const textProtocolFixedParameters = computed(() => {
  const model = textModels.value.find(item => modelPublicId(item) === textProtocolModelId.value)
  return model?.capabilities?.parameter_contract?.fixed_parameters || null
})
const activeTextModelId = computed(() => modelPublicId(activeTextModel.value))
const textProtocolModelId = computed(() => {
  const protocol = selectedProtocol.value
  const selectedTextModel = activeTextModel.value
  if (selectedTextModel && textFormatsForModel(selectedTextModel).includes(protocol)) return modelPublicId(selectedTextModel)
  const candidate = textModels.value.find(model => {
    const formats = Array.isArray(model?.supported_formats) ? model.supported_formats : []
    return formats.includes(protocol)
  })
  return modelPublicId(candidate) || modelPublicId(textModels.value[0])
})
const activeReference = computed(() => activeModel.value?.capabilities?.parameter_contract?.api_reference || activeDocument.value?.reference || {})
const contract = computed(() => activeModel.value?.capabilities?.parameter_contract || {})
const textModelProtocols = computed(() => TEXT_PROTOCOLS.filter(protocol => textFormatsForModel(activeTextModel.value).includes(protocol.id)))
const textModelProtocolSummary = computed(() => textModelProtocols.value.map(protocol => protocol.label).join(' / '))
const textModelDescription = computed(() => {
  const description = activeTextModel.value?.description || activeTextModel.value?.display_name
  if (description && description !== activeTextModelId.value) return description
  return '通过平台统一网关调用该已发布文本模型；平台会根据绑定渠道完成路由、鉴权隔离和协议转换，用户只需要填写平台 API Key 与对外模型 ID。'
})

watch(textModelProtocols, protocols => {
  if (!protocols.some(protocol => protocol.id === textModelProtocol.value)) {
    textModelProtocol.value = protocols[0]?.id || 'openai'
  }
}, { immediate: true })

const fixedEntries = computed(() => Object.entries(contract.value.fixed_parameters || {}).map(([name, value]) => ({ name, value })))
const allowedEntries = computed(() => Object.entries(contract.value.allowed_parameters || {}).map(([name, rule]) => ({ name, rule: rule && typeof rule === 'object' ? rule : {} })))

function formatValue(value) {
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  return String(value)
}

function parameterRule(rule = {}) {
  if (Array.isArray(rule.choices) && rule.choices.length) return rule.choices.join(' / ')
  const parts = []
  if (rule.min !== undefined) parts.push(`${rule.min}–${rule.max ?? '∞'}`)
  if (rule.step !== undefined) parts.push(`步长 ${rule.step}`)
  return parts.join('，') || '由调用档案约束'
}

function parameterType(rule = {}) {
  if (Array.isArray(rule.choices) && rule.choices.length) return 'enum'
  if (rule.min !== undefined || rule.max !== undefined || rule.step !== undefined) return 'number'
  return 'string'
}

const parameterRows = computed(() => {
  const rows = []
  const seen = new Set()
  const add = row => {
    if (!row?.name || seen.has(row.name)) return
    seen.add(row.name)
    rows.push(row)
  }
  fixedEntries.value.forEach(entry => add({
    name: entry.name,
    type: typeof entry.value,
    kind: 'fixed',
    label: '固定规格',
    description: `固定为 ${formatValue(entry.value)}；可省略，传入不同值将返回 HTTP 400。`,
  }))
  allowedEntries.value.forEach(entry => add({
    name: entry.name,
    type: parameterType(entry.rule),
    kind: 'billable',
    label: '可传 · 按实际值计费',
    description: `${parameterRule(entry.rule)}；默认 ${entry.rule.default ?? '无'}。`,
  }))
  ;(activeReference.value.passthrough_parameters || []).forEach(field => add({
    ...field,
    kind: 'supported',
    label: '可传',
  }))
  ;(activeReference.value.blocked_parameters || []).forEach(field => add({
    ...field,
    type: field.type || '—',
    kind: 'blocked',
    label: field.restriction === 'platform' ? '平台不支持' : '需独立 SKU',
  }))
  return rows
})

const requestRows = computed(() => {
  const rows = []
  const seen = new Set()
  const add = row => {
    if (!row?.name || seen.has(row.name)) return
    seen.add(row.name)
    rows.push(row)
  }
  ;(activeReference.value.request_fields || []).forEach(field => add({
    ...field,
    kind: field.required ? 'required' : 'optional',
    label: field.required ? '必填' : '可选',
  }))
  parameterRows.value.forEach(add)
  return rows
})

const submitResponseRows = computed(() => (activeReference.value.response_fields || []).map(field => ({
  ...field,
  label: '成功返回',
})))

const taskResponseRows = computed(() => (activeReference.value.task_fields || []).map(field => ({
  ...field,
  label: '成功返回',
})))

const queryRequestFields = [
  {
    name: 'task_id',
    type: 'string',
    label: '必填',
    description: '创建任务响应中的平台任务 ID，作为 URL 路径参数传入。',
  },
]

const fixedSpecification = computed(() => {
  if (!fixedEntries.value.length) return '—'
  return fixedEntries.value.map(entry => `${entry.name}=${formatValue(entry.value)}`).join('，')
})

const syncEndpointPath = computed(() => (
  activeReference.value.request_path ||
  activeDocument.value?.meta?.endpoint ||
  '/v1/images/generations'
))
const syncEndpointUrl = computed(() => `${props.baseOrigin}${syncEndpointPath.value}`)
const syncProfile = computed(() => activeDocument.value?.profile || '')

function syncMetaFields(kind) {
  const fieldName = kind === 'request' ? 'requestFields' : 'responseFields'
  const configured = activeDocument.value?.meta?.[fieldName]
  if (Array.isArray(configured) && configured.length) return configured
  if (documentGroup(activeDocument.value) === 'image') return CAPABILITY_META.openai_image[fieldName] || []
  if (documentGroup(activeDocument.value) === 'embedding') return CAPABILITY_META.openai_embedding[fieldName] || []
  if (documentGroup(activeDocument.value) === 'rerank') return CAPABILITY_META.openai_rerank[fieldName] || []
  return []
}

const syncRequestRows = computed(() => {
  const fields = [
    ...(activeReference.value.request_fields || syncMetaFields('request')),
    ...(activeReference.value.passthrough_parameters || []),
  ]
  return fields.map(field => ({
    ...field,
    kind: field.required ? 'required' : 'optional',
    label: field.required ? '必填' : '可选',
  }))
})

const syncResponseRows = computed(() => (
  (activeReference.value.response_fields || syncMetaFields('response')).map(field => ({
    ...field,
    label: '成功返回',
  }))
))

function usesMinimalImagePayload(modelId) {
  return String(modelId || '').toLowerCase().startsWith('gpt-image-2')
}

function isWanMediaModel(modelId) {
  return String(modelId || '').toLowerCase().includes('wan')
}

function addExampleDefault(parameters, fixedNames, name, value) {
  if (!fixedNames.has(name) && !Object.prototype.hasOwnProperty.call(parameters, name)) {
    parameters[name] = value
  }
}

const syncRequestObject = computed(() => {
  const modelId = activeModelId.value || 'YOUR_PUBLISHED_MODEL'
  if (syncProfile.value === 'openai_embedding') {
    return {
      model: modelId,
      input: '请把这句话转换为向量',
    }
  }
  if (syncProfile.value === 'openai_rerank') {
    return {
      model: modelId,
      query: '什么是向量检索？',
      documents: [
        '向量检索会把文本转换为向量，并按相似度召回候选结果。',
        '今天天气晴朗，适合户外活动。',
        'Rerank 模型会对候选文档重新计算与查询的相关性分数。',
      ],
      top_n: 2,
    }
  }
  const body = {
    model: modelId,
    prompt: '一张干净的产品海报，白色背景，柔和自然光',
  }
  if (!usesMinimalImagePayload(modelId)) {
    body.n = 1
    body.size = '1024x1024'
  }
  return body
})

const syncRequestJson = computed(() => JSON.stringify(syncRequestObject.value, null, 2))
const syncRequestPython = computed(() => syncRequestJson.value.replace(/\btrue\b/g, 'True').replace(/\bfalse\b/g, 'False').replace(/\bnull\b/g, 'None'))

const syncCurlExample = computed(() => `curl ${syncEndpointUrl.value} \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${props.apiKey || 'YOUR_API_KEY'}" \\
  -d '${syncRequestJson.value}'`)

const syncTsExample = computed(() => `const response = await fetch('${syncEndpointUrl.value}', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${props.apiKey || 'YOUR_API_KEY'}',
  },
  body: JSON.stringify(${syncRequestJson.value}),
});

if (!response.ok) throw new Error(await response.text());
console.log(await response.json());`)

const syncPythonExample = computed(() => `import requests

response = requests.post(
    '${syncEndpointUrl.value}',
    headers={
        'Content-Type': 'application/json',
        'Authorization': 'Bearer ${props.apiKey || 'YOUR_API_KEY'}',
    },
    json=${syncRequestPython.value},
    timeout=120,
)
response.raise_for_status()
print(response.json())`)

const syncJavaExample = computed(() => `import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;

HttpClient client = HttpClient.newHttpClient();
String body = """
${syncRequestJson.value}
""";

HttpRequest request = HttpRequest.newBuilder()
    .uri(URI.create("${syncEndpointUrl.value}"))
    .header("Content-Type", "application/json")
    .header("Authorization", "Bearer ${props.apiKey || 'YOUR_API_KEY'}")
    .POST(HttpRequest.BodyPublishers.ofString(body))
    .build();

HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
System.out.println(response.body());`)

const syncCodeExample = computed(() => ({
  curl: syncCurlExample.value,
  ts: syncTsExample.value,
  python: syncPythonExample.value,
  java: syncJavaExample.value,
}[syncCodeLanguage.value] || syncCurlExample.value))

const syncResponseExample = computed(() => {
  if (syncProfile.value === 'openai_embedding') {
    return JSON.stringify({
      object: 'list',
      data: [{ object: 'embedding', index: 0, embedding: [0.0123, -0.0456, 0.0789] }],
      model: activeModelId.value || 'YOUR_PUBLISHED_MODEL',
      usage: { prompt_tokens: 8, total_tokens: 8 },
    }, null, 2)
  }
  if (syncProfile.value === 'openai_rerank') {
    return JSON.stringify({
      id: 'rerank-8f2c1a',
      results: [
        { index: 2, relevance_score: 0.9812 },
        { index: 0, relevance_score: 0.8421 },
      ],
      usage: { total_tokens: 48 },
    }, null, 2)
  }
  if (documentGroup(activeDocument.value) === 'image' && usesMinimalImagePayload(activeModelId.value)) {
    return JSON.stringify({
      created: 1785340800,
      data: [{ b64_json: 'iVBORw0KGgoAAAANSUhEUgAA...' }],
      usage: { input_tokens: 23, output_tokens: 158, total_tokens: 181 },
    }, null, 2)
  }
  return JSON.stringify({
    created: 1785340800,
    data: [{ url: 'https://example.com/generated-image.png' }],
  }, null, 2)
})

function pricingSummary(model) {
  const pricing = model?.pricing || {}
  const currency = pricing.currency || 'CNY'
  const amount = value => Number(value || 0).toFixed(4)
  if (pricing.mode === 'second' || pricing.mode === 'tiered_second') return `${currency} ${amount(pricing.second)} / 秒`
  if (pricing.mode === 'request') return `${currency} ${amount(pricing.request)} / 次`
  const parts = []
  if (Number(pricing.input || 0) > 0) parts.push(`输入 ${amount(pricing.input)}`)
  if (Number(pricing.output || 0) > 0) parts.push(`输出 ${amount(pricing.output)}`)
  if (Number(pricing.cache_creation || 0) > 0) parts.push(`缓存创建 ${amount(pricing.cache_creation)}`)
  if (Number(pricing.cache_read || 0) > 0) parts.push(`缓存命中 ${amount(pricing.cache_read)}`)
  return parts.length ? `${parts.join(' · ')} ${currency}/1M tokens` : '按发布模型定价'
}

const exampleParameters = computed(() => {
  const parameters = Object.fromEntries(
    allowedEntries.value
      .filter(entry => entry.rule.default !== undefined && entry.rule.default !== null)
      .map(entry => [entry.name, entry.rule.default])
  )
  const fixedNames = new Set(fixedEntries.value.map(entry => entry.name))
  if (activeDocument.value?.profile === 'responses_media' && isWanMediaModel(activeModelId.value)) {
    addExampleDefault(parameters, fixedNames, 'size', '1280*720')
    addExampleDefault(parameters, fixedNames, 'duration', 5)
    addExampleDefault(parameters, fixedNames, 'prompt_extend', true)
    addExampleDefault(parameters, fixedNames, 'watermark', false)
    addExampleDefault(parameters, fixedNames, 'seed', 0)
    return parameters
  }
  addExampleDefault(parameters, fixedNames, 'aspect_ratio', '16:9')
  addExampleDefault(parameters, fixedNames, 'seed', 0)
  return parameters
})

const requestBody = computed(() => {
  const body = {
    model: activeModelId.value || 'YOUR_PUBLISHED_MODEL',
    prompt: activeDocument.value?.profile === 'vidu_text2image'
      ? '一只橘猫坐在未来感城市的雨夜窗边，电影光影'
      : '一只小狗在河边喝水，清晨柔和光线，镜头缓慢推进',
    ...exampleParameters.value,
  }
  if (activeDocument.value?.profile === 'vidu_img2video') {
    body.images = ['https://example.com/reference-image.jpg']
  }
  return JSON.stringify(body, null, 2)
})

const pythonRequestBody = computed(() => requestBody.value.replace(/\btrue\b/g, 'True').replace(/\bfalse\b/g, 'False').replace(/\bnull\b/g, 'None'))
const languageTitle = value => languages.find(language => language.value === value)?.label || 'cURL'

const curlExample = computed(() => `curl ${props.baseOrigin}/v1/responses \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${props.apiKey || 'YOUR_API_KEY'}" \\
  -d '${requestBody.value}'`)

const tsExample = computed(() => `const submit = await fetch('${props.baseOrigin}/v1/responses', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${props.apiKey || 'YOUR_API_KEY'}',
  },
  body: JSON.stringify(${requestBody.value}),
});

if (!submit.ok) throw new Error(await submit.text());
const { task_id } = await submit.json();
console.log(task_id);`)

const pythonExample = computed(() => `import requests

headers = {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${props.apiKey || 'YOUR_API_KEY'}',
}
submit = requests.post(
    '${props.baseOrigin}/v1/responses',
    headers=headers,
    json=${pythonRequestBody.value},
    timeout=60,
)
submit.raise_for_status()
task_id = submit.json()['task_id']
print(task_id)`)

const javaExample = computed(() => `import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;

HttpClient client = HttpClient.newHttpClient();
String body = """
${requestBody.value}
""";

HttpRequest request = HttpRequest.newBuilder()
    .uri(URI.create("${props.baseOrigin}/v1/responses"))
    .header("Content-Type", "application/json")
    .header("Authorization", "Bearer ${props.apiKey || 'YOUR_API_KEY'}")
    .POST(HttpRequest.BodyPublishers.ofString(body))
    .build();

HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
System.out.println(response.body());
// 从 JSON 响应中读取 task_id，用于后续查询任务。`)

const createCodeExample = computed(() => ({
  curl: curlExample.value,
  ts: tsExample.value,
  python: pythonExample.value,
  java: javaExample.value,
}[createCodeLanguage.value] || curlExample.value))

const queryCurlExample = computed(() => `curl ${props.baseOrigin}/v1/tasks/TASK_ID \\
  -H "Authorization: Bearer ${props.apiKey || 'YOUR_API_KEY'}"`)

const queryTsExample = computed(() => `const taskId = 'TASK_ID';
const response = await fetch('${props.baseOrigin}/v1/tasks/' + taskId, {
  headers: { Authorization: 'Bearer ${props.apiKey || 'YOUR_API_KEY'}' },
});

if (!response.ok) throw new Error(await response.text());
const { task } = await response.json();
const resultUrl = task.result_url ? new URL(task.result_url, '${props.baseOrigin}').href : null;
console.log(task.status, resultUrl);`)

const queryPythonExample = computed(() => `import requests
from urllib.parse import urljoin

task_id = 'TASK_ID'
response = requests.get(
    f'${props.baseOrigin}/v1/tasks/{task_id}',
    headers={'Authorization': 'Bearer ${props.apiKey || 'YOUR_API_KEY'}'},
    timeout=30,
)
response.raise_for_status()
task = response.json()['task']
result_url = urljoin('${props.baseOrigin}', task.get('result_url') or '')
print(task['status'], result_url or None)`)

const queryJavaExample = computed(() => `import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;

String taskId = "TASK_ID";
HttpRequest request = HttpRequest.newBuilder()
    .uri(URI.create("${props.baseOrigin}/v1/tasks/" + taskId))
    .header("Authorization", "Bearer ${props.apiKey || 'YOUR_API_KEY'}")
    .GET()
    .build();

HttpResponse<String> response = HttpClient.newHttpClient()
    .send(request, HttpResponse.BodyHandlers.ofString());
System.out.println(response.body());`)

const queryCodeExample = computed(() => ({
  curl: queryCurlExample.value,
  ts: queryTsExample.value,
  python: queryPythonExample.value,
  java: queryJavaExample.value,
}[queryCodeLanguage.value] || queryCurlExample.value))

const submitResponseExample = computed(() => JSON.stringify({
  id: 'task_abc123', object: 'response', status: 'pending', model: activeModelId.value || 'YOUR_PUBLISHED_SKU', task_id: 'task_abc123',
}, null, 2))

const taskResponseExample = computed(() => JSON.stringify({
  task: {
    id: 'task_abc123',
    task_type: documentGroup(activeDocument.value) === 'image' ? 'image' : 'video',
    model_name: activeModelId.value || 'YOUR_PUBLISHED_SKU',
    action: activeModelId.value || 'YOUR_PUBLISHED_SKU',
    status: 'success',
    progress: 100,
    result_url: 'https://...',
    error_message: null,
    created_at: '2026-07-27T16:00:00+08:00',
    started_at: '2026-07-27T16:00:01+08:00',
    completed_at: '2026-07-27T16:00:30+08:00',
  },
}, null, 2))

function copy(value) {
  navigator.clipboard.writeText(value)
  ElMessage.success('已复制')
}
</script>

<style scoped>
.capability-docs { display: grid; grid-template-columns: minmax(260px, 300px) minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); gap: 28px; align-items: stretch; width: 100%; height: 100%; min-height: 0; overflow: hidden; padding: 18px 24px 24px; box-sizing: border-box; }
.capability-nav { grid-column: 1; grid-row: 1; position: relative; align-self: stretch; height: 100%; max-height: 100%; min-height: 0; overflow-y: auto; overflow-x: hidden; padding: 0 20px 18px 0; border-right: 1px solid var(--color-border-light); overscroll-behavior: contain; scrollbar-width: thin; }
.capability-nav-kicker, .section-index { color: #6d28d9; font-size: 11px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; }
.capability-tree { display: flex; flex-direction: column; align-items: stretch; gap: 5px; min-height: 0; }
.capability-nav-group { flex: 0 0 auto; padding: 0 0 7px; border-bottom: 1px solid var(--color-border-light); }
.capability-nav-group:last-child { border-bottom: 0; }
.capability-group-trigger { display: grid; grid-template-columns: minmax(0, 1fr) auto 12px; align-items: center; gap: 7px; width: 100%; min-height: 36px; padding: 7px 2px; border: 0; background: transparent; color: var(--color-text-primary); font: inherit; font-size: 13px; font-weight: 700; text-align: left; cursor: pointer; }
.capability-group-trigger small { color: var(--color-text-muted); font-size: 10.5px; font-weight: 500; }
.capability-group-trigger:hover { color: #5b21b6; }
.capability-group-trigger:focus-visible, .capability-nav-item:focus-visible { outline: 2px solid #a78bfa; outline-offset: 2px; }
.capability-chevron { width: 7px; height: 7px; border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor; transform: rotate(-45deg); transition: transform .18s ease; }
.capability-chevron.expanded { transform: rotate(45deg); }
.capability-nav-children { display: flex; flex-direction: column; align-items: stretch; gap: 2px; margin: 0 0 2px 7px; padding: 2px 0 2px 10px; border-left: 1px solid #e6e1f0; }
.capability-nav-item { display: flex; width: 100%; align-items: center; gap: 8px; min-height: 36px; padding: 7px 8px 7px 10px; border: 0; border-left: 2px solid transparent; border-radius: 0 5px 5px 0; background: transparent; color: var(--color-text-secondary); font: inherit; text-align: left; cursor: pointer; transition: background-color .18s ease, color .18s ease, border-color .18s ease; }
.capability-nav-item:hover { background: #f8f7fb; color: #5b21b6; }
.capability-nav-item.active { border-left-color: #7c3aed; background: #f5f3ff; color: #5b21b6; }
.capability-nav-marker { width: 5px; height: 5px; flex: 0 0 5px; border-radius: 50%; background: #b7a7e8; }
.capability-nav-item.active .capability-nav-marker { background: #7c3aed; }
.capability-nav-copy { display: block; min-width: 0; }
.capability-nav-copy b { overflow-wrap: anywhere; color: inherit; font-family: var(--font-mono); font-size: 11.5px; font-weight: 600; line-height: 1.35; }
.capability-nav-copy small, .capability-nav-copy span:not(:first-child), .capability-nav-item small { display: none !important; }
.capability-empty-nav { padding: 10px 0; color: var(--color-text-muted); font-size: 12px; line-height: 1.6; }
.capability-content { grid-column: 2; grid-row: 1; align-self: stretch; min-width: 0; height: 100%; max-height: 100%; min-height: 0; overflow-y: auto; padding: 0 2px 32px; overscroll-behavior: contain; scrollbar-width: thin; }
.capability-nav::-webkit-scrollbar, .capability-content::-webkit-scrollbar { width: 6px; }
.capability-nav::-webkit-scrollbar-thumb, .capability-content::-webkit-scrollbar-thumb { background: rgba(124, 58, 237, .18); border-radius: 999px; }
.capability-tree-skeleton { pointer-events: none; }
.cap-skeleton-line { display: block; height: 12px; border-radius: 5px; background: linear-gradient(90deg, #f1eef7 25%, #e8e2f4 37%, #f1eef7 63%); background-size: 400% 100%; animation: cap-skeleton-shimmer 1.3s ease infinite; }
.capability-tree-skeleton .capability-nav-group { display: flex; flex-direction: column; gap: 9px; padding: 10px 0 14px; }
.cap-skeleton-group { width: 58%; height: 14px; }
.capability-tree-skeleton .capability-nav-children { display: flex; flex-direction: column; gap: 9px; margin-left: 7px; padding-left: 10px; border-left: 1px solid #ece8f5; }
.cap-skeleton-item { width: 76%; height: 11px; }
.cap-skeleton-item:nth-child(2) { width: 64%; }
.cap-skeleton-item:nth-child(3) { width: 82%; }
.docs-skeleton { max-width: 900px; padding-top: 6px; }
.cap-skeleton-breadcrumb { width: 220px; height: 11px; margin-bottom: 24px; }
.cap-skeleton-title { width: min(420px, 70%); height: 30px; margin-bottom: 14px; }
.cap-skeleton-desc { width: min(640px, 90%); height: 13px; margin-bottom: 34px; }
.cap-skeleton-facts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 38px; }
.cap-skeleton-fact { padding: 14px; border: 1px solid var(--color-border-light); border-radius: 7px; }
.cap-skeleton-fact-label { width: 40%; height: 10px; margin-bottom: 10px; }
.cap-skeleton-fact-value { width: 70%; height: 13px; }
.cap-skeleton-section { display: flex; flex-direction: column; gap: 12px; margin-bottom: 34px; }
.cap-skeleton-heading { width: 180px; height: 18px; margin-bottom: 4px; }
.cap-skeleton-section > .cap-skeleton-line { width: 100%; }
.cap-skeleton-section > .cap-skeleton-short { width: 62%; }
.docs-load-error .docs-retry-btn { margin-top: 16px; padding: 8px 16px; border: 1px solid #c4b5fd; border-radius: 6px; background: #faf5ff; color: #6d28d9; font-size: 12px; font-weight: 600; cursor: pointer; }
.docs-load-error .docs-retry-btn:hover { background: #f3e8ff; }
@keyframes cap-skeleton-shimmer { 0% { background-position: 100% 50%; } 100% { background-position: 0 50%; } }
.doc-breadcrumb { display: flex; gap: 7px; margin-bottom: 17px; color: var(--color-text-muted); font-size: 12px; }
.doc-breadcrumb i { color: #c4b5fd; font-style: normal; }.doc-breadcrumb b { color: #6d28d9; font-weight: 600; }
.capability-hero { padding: 4px 0 26px; border-bottom: 1px solid var(--color-border-light); }
.capability-hero h2 { margin: 0 0 8px; color: var(--color-text-primary); font-size: 28px; letter-spacing: -.025em; }.capability-hero p { max-width: 660px; margin: 0; color: var(--color-text-secondary); font-size: 13px; line-height: 1.75; }
.doc-section { padding: 25px 0; border-bottom: 1px solid var(--color-border-light); }.doc-section:last-child { border-bottom: 0; }.section-heading { display: flex; justify-content: space-between; gap: 20px; margin-bottom: 14px; }.section-heading > div { display: flex; align-items: baseline; gap: 9px; }.section-heading h3 { margin: 0; color: var(--color-text-primary); font-size: 18px; }.section-heading p { max-width: 500px; margin: 0; color: var(--color-text-secondary); font-size: 12px; line-height: 1.65; }.section-heading code { font-family: var(--font-mono); }
.sku-picker { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }.sku-option { display: grid; gap: 4px; min-width: 188px; padding: 9px 11px; border: 1px solid var(--color-border-light); border-radius: 6px; background: #fff; color: var(--color-text-secondary); text-align: left; cursor: pointer; }.sku-option:hover { border-color: #c4b5fd; }.sku-option.active { border-color: #7c3aed; background: #faf5ff; }.sku-option code { color: #4c1d95; font-family: var(--font-mono); font-size: 12px; }.sku-option span { font-family: var(--font-mono); font-size: 10.5px; }.sku-facts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); overflow: hidden; border: 1px solid var(--color-border-light); border-radius: 6px; }.sku-facts > div { min-width: 0; padding: 9px 11px; border-right: 1px solid var(--color-border-light); }.sku-facts > div:last-child { border-right: 0; }.sku-facts span { display: block; margin-bottom: 4px; color: var(--color-text-muted); font-size: 10.5px; font-weight: 700; }.sku-facts code, .sku-facts b { overflow-wrap: anywhere; color: var(--color-text-primary); font-family: var(--font-mono); font-size: 11.5px; font-weight: 500; }
.text-protocol-wrapper :deep(.protocol-content) { padding-top: 0; }.text-protocol-switch { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px; }.text-protocol-switch button { display: inline-flex; align-items: center; gap: 7px; min-height: 34px; padding: 7px 11px; border: 1px solid var(--color-border-light); border-radius: 6px; background: #fff; color: var(--color-text-secondary); font-size: 12px; font-weight: 600; cursor: pointer; transition: background-color .18s ease, border-color .18s ease, color .18s ease; }.text-protocol-switch button:hover { border-color: #c4b5fd; color: #5b21b6; }.text-protocol-switch button.active { border-color: #7c3aed; background: #faf5ff; color: #5b21b6; }.format-dot { width: 7px; height: 7px; border-radius: 999px; flex: 0 0 auto; }
.endpoint-row { display: flex; align-items: stretch; width: fit-content; max-width: 100%; overflow: hidden; margin-bottom: 13px; border: 1px solid #ddd6fe; border-radius: 6px; }.endpoint-row span { padding: 7px 9px; color: #6d28d9; background: #ede9fe; font-family: var(--font-mono); font-size: 12px; font-weight: 700; }.endpoint-row code { padding: 7px 10px; overflow-wrap: anywhere; color: var(--color-text-primary); font-family: var(--font-mono); font-size: 12px; }.compact-endpoint { margin: 0 0 10px; }.table-wrap { overflow-x: auto; }.doc-table { width: 100%; min-width: 610px; border-collapse: collapse; font-size: 12px; }.doc-table th, .doc-table td { padding: 8px 9px; border: 1px solid #ebe9f2; color: var(--color-text-secondary); line-height: 1.55; text-align: left; vertical-align: top; }.doc-table th { color: var(--color-text-secondary); background: #f8f7fb; font-weight: 700; }.doc-table td:first-child { color: var(--color-text-primary); }.doc-table code { color: #5b21b6; font-family: var(--font-mono); font-size: 11px; }.request-table td:nth-child(1), .response-table td:nth-child(1) { width: 19%; }.request-table td:nth-child(2), .response-table td:nth-child(2) { width: 13%; white-space: nowrap; }.request-table td:nth-child(3), .response-table td:nth-child(3) { width: 18%; white-space: nowrap; }.parameter-fixed td { background: #faf5ff; }.parameter-blocked td { background: #fffaf5; }.field-status { display: inline-block; padding: 2px 5px; border-radius: 4px; font-size: 10.5px; font-weight: 700; white-space: nowrap; }.field-status.required { color: #9f1239; background: #fff1f2; }.field-status.optional { color: #475569; background: #f1f5f9; }.field-status.fixed { color: #6d28d9; background: #ede9fe; }.field-status.billable { color: #047857; background: #ecfdf5; }.field-status.supported { color: #1d4ed8; background: #eff6ff; }.field-status.blocked { color: #b45309; background: #fffbeb; }.field-status.returned { color: #0f766e; background: #f0fdfa; }.task-query-section h4 { margin: 18px 0 8px; color: var(--color-text-primary); font-size: 13px; }.doc-note { margin: 9px 0 0; color: var(--color-text-muted); font-size: 11.5px; line-height: 1.65; }
.adapter-callout { margin-bottom: 12px; padding: 12px 13px; border: 1px solid #ddd6fe; border-radius: 7px; background: #faf5ff; }.adapter-callout strong { color: #5b21b6; font-size: 12px; }.adapter-callout p { margin: 5px 0 10px; color: var(--color-text-secondary); font-size: 12px; line-height: 1.65; }.adapter-flow { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; color: #6b7280; font-size: 11px; }.adapter-flow code { padding: 4px 6px; border: 1px solid #ddd6fe; border-radius: 4px; background: #fff; color: #5b21b6; font-family: var(--font-mono); }.adapter-flow span { padding: 0 2px; color: #7c3aed; font-size: 11px; }.adapter-table td:nth-child(1), .adapter-table td:nth-child(2) { white-space: nowrap; }.language-tabs { display: flex; gap: 2px; padding-bottom: 0; border-bottom: 1px solid var(--color-border-light); }.language-tabs button { padding: 8px 12px; border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--color-text-muted); font-size: 12px; cursor: pointer; }.language-tabs button:hover { color: var(--color-text-primary); }.language-tabs button.active { border-bottom-color: #7c3aed; color: #6d28d9; font-weight: 700; }.code-panel { overflow: hidden; border-radius: 0 0 7px 7px; background: #171725; }.code-panel-head { display: flex; justify-content: space-between; align-items: center; padding: 7px 11px; border-bottom: 1px solid rgba(255,255,255,.08); color: #a6adc8; font-family: var(--font-mono); font-size: 11px; }.code-panel-head button { border: 0; border-radius: 4px; background: rgba(255,255,255,.08); color: #cdd6f4; font-size: 11px; cursor: pointer; }.code-panel-head button:hover { background: rgba(255,255,255,.16); }.code-panel pre { margin: 0; padding: 14px; overflow-x: auto; color: #cdd6f4; font-family: var(--font-mono); font-size: 11.5px; line-height: 1.65; white-space: pre; }.code-panel.compact { border-radius: 6px; }.code-panel.compact pre { max-height: 190px; padding: 11px; font-size: 10.5px; }.response-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }.response-grid h4 { margin-top: 0; }.compact-table { min-width: 440px; font-size: 11px; }.tool-prep-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); overflow: hidden; border: 1px solid var(--color-border-light); border-radius: 6px; }
.tool-prep-item { min-width: 0; padding: 10px 12px; border-right: 1px solid var(--color-border-light); }
.tool-prep-item:last-child { border-right: 0; }
.tool-prep-item > span { display: block; margin-bottom: 5px; color: var(--color-text-muted); font-size: 10.5px; font-weight: 700; }
.tool-copy-row { display: flex; align-items: center; gap: 8px; }
.tool-copy-row code { overflow-wrap: anywhere; color: var(--color-text-primary); font-family: var(--font-mono); font-size: 11.5px; }
.tool-copy-row button { flex: 0 0 auto; padding: 3px 7px; border: 1px solid #ddd6fe; border-radius: 4px; background: #faf5ff; color: #6d28d9; font-size: 10.5px; font-weight: 600; cursor: pointer; }
.tool-copy-row button:hover { background: #f3e8ff; }
.tool-prep-protocol { color: var(--color-text-primary); font-family: var(--font-mono); font-size: 11.5px; font-weight: 500; }
.tool-step-list { display: flex; flex-direction: column; gap: 24px; margin: 0; padding: 0; list-style: none; }
.tool-step { display: grid; grid-template-columns: 26px minmax(0, 1fr); gap: 12px; }
.tool-step-index { display: flex; align-items: center; justify-content: center; width: 24px; height: 24px; margin-top: 1px; border-radius: 999px; background: #ede9fe; color: #6d28d9; font-family: var(--font-mono); font-size: 11.5px; font-weight: 700; }
.tool-step-body h4 { margin: 0 0 6px; color: var(--color-text-primary); font-size: 14px; }
.tool-step-body p { margin: 0 0 6px; color: var(--color-text-secondary); font-size: 12.5px; line-height: 1.7; }
.tool-step-links { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.tool-step-links a { padding: 5px 9px; border: 1px solid #ddd6fe; border-radius: 5px; background: #faf5ff; color: #6d28d9; font-size: 11.5px; font-weight: 600; text-decoration: none; }
.tool-step-links a:hover { background: #f3e8ff; }
.tool-step-figures { display: flex; flex-direction: column; gap: 10px; max-width: 880px; margin-top: 11px; }
.tool-step-figure { margin: 0; overflow: hidden; border: 1px solid var(--color-border-light); border-radius: 8px; background: #fff; }
.tool-step-figure a { display: block; }
.tool-step-figure img { display: block; width: 100%; height: auto; }
.tool-step-figure figcaption { padding: 7px 10px; border-top: 1px solid var(--color-border-light); color: var(--color-text-muted); font-size: 11px; line-height: 1.55; }
.tool-note-list { display: flex; flex-direction: column; gap: 8px; margin: 0; padding: 0 0 0 18px; color: var(--color-text-secondary); font-size: 12px; line-height: 1.7; }
.tool-note-list li::marker { color: #7c3aed; }
.capability-no-model { max-width: 620px; padding: 46px 0; border-top: 1px solid var(--color-border-light); border-bottom: 1px solid var(--color-border-light); }.capability-no-model .capability-nav-kicker { margin-bottom: 8px; }.capability-no-model h2 { margin: 0 0 8px; color: var(--color-text-primary); font-size: 22px; letter-spacing: -.02em; }.capability-no-model p { max-width: 570px; margin: 0; color: var(--color-text-secondary); font-size: 13px; line-height: 1.7; }
@media (max-width: 960px) { .capability-docs { grid-template-columns: 1fr; height: auto; max-height: none; overflow-y: auto; padding: 14px 16px 24px; }.capability-nav { position: static; height: auto; max-height: none; overflow: visible; padding: 0 0 14px; border-right: 0; border-bottom: 1px solid var(--color-border-light); }.capability-content { height: auto; max-height: none; overflow: visible; padding: 0 0 24px; }.capability-tree { display: flex; flex-direction: column; align-items: stretch; gap: 8px; }.capability-nav-group { padding: 0; border-bottom: 0; }.sku-facts, .tool-prep-grid, .cap-skeleton-facts { grid-template-columns: 1fr; }.sku-facts > div, .tool-prep-item { border-right: 0; border-bottom: 1px solid var(--color-border-light); }.sku-facts > div:last-child, .tool-prep-item:last-child { border-bottom: 0; } }
@media (max-width: 600px) { .capability-hero h2 { font-size: 24px; }.doc-table { min-width: 560px; }.endpoint-row { width: 100%; }.endpoint-row code { flex: 1; }.capability-nav-item { min-height: 38px; } }
</style>
