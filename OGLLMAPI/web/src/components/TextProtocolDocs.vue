<template>
  <section class="text-protocol-docs" :class="{ embedded }" aria-label="文本模型 API 文档">
    <aside v-if="!embedded" class="protocol-nav" aria-label="文本模型 API 目录">
      <div class="protocol-nav-heading">
        <span>平台文本 API</span>
        <small>3 种格式</small>
      </div>
      <nav>
        <button
          v-for="protocol in protocols"
          :key="protocol.id"
          type="button"
          class="protocol-nav-item"
          :class="{ active: currentProtocol === protocol.id }"
          :aria-current="currentProtocol === protocol.id ? 'page' : undefined"
          @click="currentProtocol = protocol.id"
        >
          <span class="protocol-marker" :style="{ background: protocol.color }"></span>
          <span class="protocol-nav-label">
            <b>{{ protocol.navLabel }}</b>
          </span>
        </button>
      </nav>
    </aside>

    <main class="protocol-content">
      <nav class="protocol-breadcrumb" aria-label="当前位置">
        <span>平台文本 API</span><i>/</i><b>{{ activeProtocol.title }}</b>
      </nav>

      <header class="protocol-hero">
        <span class="protocol-hero-badge" :style="{ color: activeProtocol.color, background: activeProtocol.tint }">{{ activeProtocol.badge }}</span>
        <h2>{{ activeProtocol.title }}</h2>
        <p>{{ activeProtocol.description }}</p>
      </header>

      <div class="routing-note">
        <b>调用说明</b>
        用户只调用本平台地址并传入平台已发布的 <code>model</code>。平台会根据模型绑定、渠道可用性和协议适配规则完成内部路由；请勿在请求中填写供应商地址、供应商密钥或渠道内部模型名。
      </div>

      <section class="protocol-section">
        <div class="section-heading"><span>01</span><h3>接口地址与认证</h3></div>
        <div class="endpoint-row"><b>POST</b><code>{{ activeProtocol.endpoint }}</code></div>
        <div class="table-wrap">
          <table class="protocol-table">
            <thead><tr><th>请求头</th><th>值</th><th>说明</th></tr></thead>
            <tbody>
              <tr><td><code>Content-Type</code></td><td><code>application/json</code></td><td>请求体使用 JSON 编码。</td></tr>
              <tr><td><code>Authorization</code></td><td><code>Bearer {{ apiKey || 'YOUR_API_KEY' }}</code></td><td>推荐方式：在平台“API 密钥”中创建的访问密钥。</td></tr>
              <tr><td><code>x-api-key</code></td><td><code>{{ apiKey || 'YOUR_API_KEY' }}</code></td><td>等价认证方式，适合部分 Claude / Anthropic 客户端。</td></tr>
              <tr v-for="header in activeProtocol.extraHeaders" :key="header.name"><td><code>{{ header.name }}</code></td><td><code>{{ header.value }}</code></td><td>{{ header.description }}</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="protocol-section">
        <div class="section-heading"><span>02</span><h3>请求字段</h3></div>
        <div class="table-wrap">
          <table class="protocol-table">
            <thead><tr><th>字段</th><th>类型</th><th>必填</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in activeProtocol.requestFields" :key="field.name">
                <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td><span class="field-required" :class="{ optional: !field.required }">{{ field.required ? '必填' : '可选' }}</span></td><td>{{ field.description }}<span v-if="isIgnoredParam(field.name)" class="field-pin">本模型忽略此参数（服务端不透传上游）</span><span v-else-if="forcedValueOf(field.name)" class="field-pin">本模型固定为 {{ forcedValueOf(field.name) }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="section-note">{{ activeProtocol.requestNote }}</p>
        <p v-if="ignoredParams.length" class="section-note model-fixed-note">
          模型 <code>{{ publicModel }}</code> 的固定参数约定：<code>{{ ignoredParams.join('、') }}</code> 由平台在服务端移除，不会透传给上游模型（输出长度等由模型自行决定）。
        </p>
      </section>

      <section class="protocol-section">
        <div class="section-heading"><span>03</span><h3>调用示例</h3></div>
        <div class="language-tabs" role="tablist" aria-label="示例语言">
          <button v-for="language in languages" :key="language.id" type="button" :class="{ active: languageId === language.id }" @click="languageId = language.id">{{ language.label }}</button>
        </div>
        <div class="code-panel">
          <div class="code-head"><span>{{ activeLanguage.label }} · {{ activeProtocol.exampleLabel }}</span><button type="button" @click="copy(activeExample)">复制代码</button></div>
          <pre><code>{{ activeExample }}</code></pre>
        </div>
        <div class="stream-callout">
          <b>流式输出</b>
          <span>{{ activeProtocol.streamTip }}</span>
        </div>
      </section>

      <section class="protocol-section">
        <div class="section-heading"><span>04</span><h3>成功响应</h3></div>
        <div class="code-panel compact"><pre><code>{{ activeProtocol.responseExample }}</code></pre></div>
        <div class="table-wrap">
          <table class="protocol-table">
            <thead><tr><th>字段</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="field in activeProtocol.responseFields" :key="field.name"><td><code>{{ field.name }}</code></td><td>{{ field.description }}</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="protocol-section protocol-tips">
        <div class="section-heading"><span>05</span><h3>使用建议</h3></div>
        <ul>
          <li>使用已发布模型 ID：<code>{{ modelId || 'YOUR_PUBLISHED_MODEL' }}</code>，不要使用渠道内部模型名称。</li>
          <li>可通过 <code>GET {{ baseOrigin }}/v1/models</code> 获取当前 API Key 可调用的模型列表。</li>
          <li>复制本页示例时使用平台自动填入的 Host、API Key 与已发布模型 ID；内部供应商与渠道路由由平台处理。</li>
          <li>不同模型的能力、上下文长度、价格和缓存计费以“模型管理”和模型能力文档为准。</li>
        </ul>
      </section>
    </main>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps({
  baseOrigin: { type: String, required: true },
  apiKey: { type: String, default: '' },
  modelId: { type: String, default: '' },
  initialProtocol: { type: String, default: 'openai' },
  embedded: { type: Boolean, default: false },
  // 模型参数契约中的固定参数（来自 /v1/models capabilities.parameter_contract）。
  // 值为 null 的键表示服务端固定不透传（如思考型模型 SKU 的 max_tokens）。
  fixedParameters: { type: Object, default: null },
})

const languages = [
  { id: 'curl', label: 'cURL' },
  { id: 'python', label: 'Python' },
  { id: 'javascript', label: 'JavaScript' },
]
const languageId = ref('curl')
const currentProtocol = ref(props.initialProtocol)
watch(() => props.initialProtocol, value => {
  if (['openai', 'anthropic', 'gemini'].includes(value)) currentProtocol.value = value
})

const publicModel = computed(() => props.modelId || 'YOUR_PUBLISHED_MODEL')
const bearer = computed(() => props.apiKey || 'YOUR_API_KEY')

const ignoredParams = computed(() => {
  const fixed = props.fixedParameters || {}
  return Object.keys(fixed).filter(key => fixed[key] === null)
})
const forcedParams = computed(() => {
  const fixed = props.fixedParameters || {}
  return Object.entries(fixed).filter(([, value]) => value !== null)
})
function isIgnoredParam(name) {
  return ignoredParams.value.includes(name)
}
function forcedValueOf(name) {
  const entry = forcedParams.value.find(([key]) => key === name)
  return entry ? JSON.stringify(entry[1]) : ''
}
const baseV1 = computed(() => `${props.baseOrigin}/v1`)

const protocols = computed(() => [
  {
    id: 'openai', navLabel: 'OpenAI 请求格式', shortName: 'Chat Completions', badge: 'OPENAI FORMAT', title: 'OpenAI 兼容对话接口', color: '#047857', tint: '#ecfdf5',
    description: '使用 Chat Completions 调用当前已发布文本模型；适合 OpenAI SDK、Cherry Studio、Chatbox 等兼容工具。',
    endpoint: `${baseV1.value}/chat/completions`, exampleLabel: 'Chat Completions', extraHeaders: [],
    requestFields: [
      { name: 'model', type: 'string', required: true, description: '平台已发布的对外模型 ID。' },
      { name: 'messages', type: 'array', required: true, description: '对话消息数组，每项包含 role 与 content。' },
      { name: 'stream', type: 'boolean', required: false, description: '设为 true 时以 SSE 返回增量结果。' },
      { name: 'temperature', type: 'number', required: false, description: '采样随机性；是否生效取决于模型能力。' },
      { name: 'max_tokens', type: 'integer', required: false, description: '最大输出 Token 数。' },
    ],
    requestNote: 'OpenAI 请求格式的核心是 model + messages；messages 支持 system、user、assistant 等角色，多模态字段是否可用以已发布模型能力为准。',
    streamTip: '在请求体中设置 stream: true。响应采用 text/event-stream，每个增量在 choices[0].delta 中返回。',
    responseExample: `{
  "id": "chatcmpl_xxx",
  "object": "chat.completion",
  "model": "${publicModel.value}",
  "choices": [{
    "index": 0,
    "message": { "role": "assistant", "content": "你好！" },
    "finish_reason": "stop"
  }],
  "usage": { "prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16 }
}`,
    responseFields: [
      { name: 'choices[0].message.content', description: '模型生成的文本内容。' },
      { name: 'choices[0].finish_reason', description: '停止原因，如 stop、length。' },
      { name: 'usage', description: '本次请求的 Token 用量；可用于用量核对。' },
    ],
  },
  {
    id: 'anthropic', navLabel: 'Claude 请求格式', shortName: 'Messages', badge: 'CLAUDE FORMAT', title: 'Claude Messages 接口', color: '#c2410c', tint: '#fff7ed',
    description: '使用 Messages 接口调用当前已发布文本模型；适合 Claude SDK、Anthropic Messages 调用代码和 Claude 类工具。',
    endpoint: `${baseV1.value}/messages`, exampleLabel: 'Messages', extraHeaders: [
      { name: 'anthropic-version', value: '2023-06-01（可选）', description: '为兼容 Anthropic 客户端可携带；平台当前不强制要求。' },
    ],
    requestFields: [
      { name: 'model', type: 'string', required: true, description: '平台已发布的对外模型 ID。' },
      { name: 'max_tokens', type: 'integer', required: true, description: '本次调用允许生成的最大 Token 数。' },
      { name: 'messages', type: 'array', required: true, description: '消息数组，每项包含 role 和 content。' },
      { name: 'system', type: 'string | array', required: false, description: '系统提示词。' },
      { name: 'stream', type: 'boolean', required: false, description: '设为 true 时以 Anthropic 事件格式流式返回。' },
    ],
    requestNote: 'Claude 请求格式的核心是 model + max_tokens + messages，可携带 system、多轮上下文、图片内容和工具调用字段；本平台示例使用平台 API Key 认证。',
    streamTip: '在请求体中设置 stream: true。SDK 可按 message_start、content_block_delta 等事件读取增量文本。',
    responseExample: `{
  "id": "msg_xxx",
  "type": "message",
  "role": "assistant",
  "model": "${publicModel.value}",
  "content": [{ "type": "text", "text": "你好！" }],
  "stop_reason": "end_turn",
  "usage": { "input_tokens": 12, "output_tokens": 4 }
}`,
    responseFields: [
      { name: 'content[].text', description: '模型生成的文本片段。' },
      { name: 'stop_reason', description: '停止原因，如 end_turn、max_tokens。' },
      { name: 'usage.input_tokens / output_tokens', description: '输入与输出 Token 用量。' },
    ],
  },
  {
    id: 'gemini', navLabel: 'Gemini 请求格式', shortName: 'generateContent', badge: 'GEMINI FORMAT', title: 'Gemini generateContent 接口', color: '#1d4ed8', tint: '#eff6ff',
    description: '使用 Gemini generateContent 请求格式调用当前已发布文本模型；适合已有 Gemini REST 调用的应用。',
    endpoint: `${props.baseOrigin}/v1beta/models/${publicModel.value}%3AgenerateContent`, exampleLabel: 'generateContent', extraHeaders: [],
    requestFields: [
      { name: 'contents', type: 'array', required: true, description: '对话内容数组，每个内容由 role 与 parts 组成。' },
      { name: 'contents[].parts[].text', type: 'string', required: true, description: '文本内容。' },
      { name: 'systemInstruction', type: 'object', required: false, description: '系统提示词，包含 parts 数组。' },
      { name: 'generationConfig', type: 'object', required: false, description: '生成参数，如 temperature、maxOutputTokens。' },
    ],
    requestNote: '模型 ID 位于 URL 路径中。示例将冒号写为 %3A，复制到当前同域部署时不会被前端静态路由拦截。',
    streamTip: `将路径末尾替换为 %3AstreamGenerateContent。平台按 Gemini 原生响应格式返回候选内容。`,
    responseExample: `{
  "candidates": [{
    "content": { "role": "model", "parts": [{ "text": "你好！" }] },
    "finishReason": "STOP"
  }],
  "usageMetadata": { "promptTokenCount": 12, "candidatesTokenCount": 4, "totalTokenCount": 16 }
}`,
    responseFields: [
      { name: 'candidates[0].content.parts[].text', description: '模型生成的文本内容。' },
      { name: 'candidates[0].finishReason', description: '生成停止原因。' },
      { name: 'usageMetadata', description: '本次请求的 Token 用量。' },
    ],
  },
])

const activeProtocol = computed(() => protocols.value.find(item => item.id === currentProtocol.value) || protocols.value[0])
const activeLanguage = computed(() => languages.find(item => item.id === languageId.value) || languages[0])

const openaiMaxTokensLine = computed(() =>
  isIgnoredParam('max_tokens') ? '' : ',\n    "max_tokens": 1024'
)

const examples = computed(() => ({
  openai: {
    curl: `curl ${baseV1.value}/chat/completions \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${bearer.value}" \\
  -d '{
    "model": "${publicModel.value}",
    "messages": [
      {"role": "system", "content": "你是一个有帮助的助手"},
      {"role": "user", "content": "你好，请介绍一下你自己"}
    ]${openaiMaxTokensLine.value}
  }'`,
    python: `from openai import OpenAI

# 使用本平台 /v1 地址和平台 API Key。
client = OpenAI(
    api_key="${bearer.value}",
    base_url="${baseV1.value}",
)

response = client.chat.completions.create(
    model="${publicModel.value}",
    messages=[{"role": "user", "content": "你好，请介绍一下你自己"}],
)
print(response.choices[0].message.content)`,
    javascript: `import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: '${bearer.value}',
  baseURL: '${baseV1.value}',
});

const response = await client.chat.completions.create({
  model: '${publicModel.value}',
  messages: [{ role: 'user', content: '你好，请介绍一下你自己' }],
});
console.log(response.choices[0].message.content);`,
  },
  anthropic: {
    curl: `curl ${baseV1.value}/messages \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${bearer.value}" \\
  -H "anthropic-version: 2023-06-01" \\
  -d '{
    "model": "${publicModel.value}",
    "max_tokens": 1024,
    "system": "你是一个有帮助的助手",
    "messages": [{"role": "user", "content": "你好，请介绍一下你自己"}]
  }'`,
    python: `from anthropic import Anthropic

# 使用本平台 /v1 地址和平台 API Key。
client = Anthropic(
    api_key="${bearer.value}",
    base_url="${baseV1.value}",
)

message = client.messages.create(
    model="${publicModel.value}",
    max_tokens=1024,
    messages=[{"role": "user", "content": "你好，请介绍一下你自己"}],
)
print(message.content[0].text)`,
    javascript: `import Anthropic from '@anthropic-ai/sdk';

const client = new Anthropic({
  apiKey: '${bearer.value}',
  baseURL: '${baseV1.value}',
});

const message = await client.messages.create({
  model: '${publicModel.value}',
  max_tokens: 1024,
  messages: [{ role: 'user', content: '你好，请介绍一下你自己' }],
});
console.log(message.content[0].text);`,
  },
  gemini: {
    curl: `curl ${props.baseOrigin}/v1beta/models/${publicModel.value}%3AgenerateContent \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${bearer.value}" \\
  -d '{
    "contents": [{"role": "user", "parts": [{"text": "你好，请介绍一下你自己"}]}],
    "systemInstruction": {"parts": [{"text": "你是一个有帮助的助手"}]},
    "generationConfig": {"maxOutputTokens": 1024}
  }'`,
    python: `import requests

# 使用本平台地址，认证走平台 API Key。
response = requests.post(
    "${props.baseOrigin}/v1beta/models/${publicModel.value}%3AgenerateContent",
    headers={"Authorization": "Bearer ${bearer.value}"},
    json={
        "contents": [{"role": "user", "parts": [{"text": "你好，请介绍一下你自己"}]}],
        "generationConfig": {"maxOutputTokens": 1024},
    },
)
print(response.json()["candidates"][0]["content"]["parts"][0]["text"])`,
    javascript: `const response = await fetch(
  '${props.baseOrigin}/v1beta/models/${publicModel.value}%3AgenerateContent',
  {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ${bearer.value}' },
    body: JSON.stringify({
      contents: [{ role: 'user', parts: [{ text: '你好，请介绍一下你自己' }] }],
    }),
  },
);
const data = await response.json();
console.log(data.candidates[0].content.parts[0].text);`,
  },
}))

const activeExample = computed(() => examples.value[activeProtocol.value.id]?.[languageId.value] || '')

async function copy(value) {
  if (!value) return
  try {
    await navigator.clipboard.writeText(value)
    ElMessage.success('已复制')
  } catch {
    ElMessage.error('复制失败，请手动复制')
  }
}
</script>

<style scoped>
.text-protocol-docs { display: grid; grid-template-columns: 320px minmax(0, 1fr); gap: 0; min-height: 560px; border: 1px solid var(--color-border-light); border-radius: 10px; overflow: visible; background: var(--color-bg-card); }
.text-protocol-docs.embedded { display: block; min-height: 0; overflow: visible; border: 0; border-radius: 0; background: transparent; }
.protocol-nav {
  position: sticky;
  top: calc(var(--docs-sticky-header-height, 88px) + 8px);
  z-index: 20;
  align-self: start;
  max-height: calc(100vh - var(--docs-sticky-header-height, 88px) - 24px);
  overflow-y: auto;
  padding: 20px 18px;
  border-right: 1px solid var(--color-border-light);
  border-radius: 10px 0 0 10px;
  background: #fcfcfe;
}
.protocol-nav-heading { display: flex; align-items: center; justify-content: space-between; padding: 0 4px 13px; border-bottom: 1px solid var(--color-border-light); color: var(--color-text-primary); font-size: 15px; font-weight: 700; }
.protocol-nav-heading small { color: var(--color-text-muted); font-size: 11px; font-weight: 500; }
.protocol-nav nav { padding-top: 10px; }
.protocol-nav-item { display: flex; align-items: center; width: 100%; min-height: 38px; gap: 10px; padding: 8px 10px; border: 1px solid transparent; border-radius: 7px; background: transparent; color: var(--color-text-secondary); text-align: left; cursor: pointer; }
.protocol-nav-item:hover { color: var(--color-text-primary); background: #f8f7fc; }
.protocol-nav-item.active { border-color: #ddd6fe; background: #f5f3ff; color: #5b21b6; }
.protocol-nav-label { display: block; min-width: 0; }
.protocol-nav-label b { display: block; overflow: hidden; color: inherit; font-size: 13px; line-height: 1.4; text-overflow: ellipsis; white-space: nowrap; }
.protocol-marker { width: 7px; height: 7px; margin-top: 0; border-radius: 50%; flex: 0 0 auto; }
.back-to-capabilities { width: 100%; margin-top: 18px; padding: 8px 10px; border: 1px solid var(--color-border-light); border-radius: 6px; background: #fff; color: var(--color-text-secondary); font: 600 12px var(--font-sans); text-align: left; cursor: pointer; }
.back-to-capabilities:hover { border-color: #c4b5fd; color: #6d28d9; background: #faf5ff; }
.protocol-content { min-width: 0; padding: 28px 42px 40px; }
.embedded .protocol-content { padding: 2px 4px 10px; }
.protocol-breadcrumb { display: flex; align-items: center; gap: 8px; color: var(--color-text-muted); font-size: 12px; }
.protocol-breadcrumb i { color: #c4b5fd; font-style: normal; }.protocol-breadcrumb b { color: #6d28d9; }
.protocol-hero { margin: 18px 0 28px; padding-bottom: 22px; border-bottom: 1px solid var(--color-border-light); }
.protocol-hero-badge { display: inline-block; margin-bottom: 9px; padding: 3px 7px; border-radius: 4px; font-size: 10px; font-weight: 700; letter-spacing: .04em; }
.protocol-hero h2 { margin: 0 0 8px; color: var(--color-text-primary); font-size: 27px; line-height: 1.25; }.protocol-hero p { max-width: 740px; margin: 0; color: var(--color-text-secondary); font-size: 14px; line-height: 1.75; }
.routing-note { margin-bottom: 10px; padding: 12px 14px; border: 1px solid #ddd6fe; border-radius: 7px; background: #faf5ff; color: #5b21b6; font-size: 12.5px; line-height: 1.75; }.routing-note b { margin-right: 8px; }.routing-note code, .protocol-tips code { font-family: var(--font-mono); color: #6d28d9; }
.protocol-section { margin-top: 30px; }.section-heading { display: flex; align-items: center; gap: 10px; margin-bottom: 13px; }.section-heading span { color: #7c3aed; font: 700 13px var(--font-mono); }.section-heading h3 { margin: 0; color: var(--color-text-primary); font-size: 18px; }
.endpoint-row { display: flex; align-items: center; width: fit-content; max-width: 100%; margin-bottom: 14px; overflow: hidden; border: 1px solid #ddd6fe; border-radius: 6px; background: #fff; }.endpoint-row b { padding: 8px 10px; color: #6d28d9; background: #f3e8ff; font: 700 12px var(--font-mono); }.endpoint-row code { min-width: 0; padding: 8px 12px; overflow-wrap: anywhere; color: var(--color-text-primary); font: 12px var(--font-mono); }
.table-wrap { overflow-x: auto; }.protocol-table { width: 100%; min-width: 640px; border-collapse: collapse; font-size: 12px; }.protocol-table th, .protocol-table td { padding: 9px 10px; border: 1px solid #ebe9f4; text-align: left; vertical-align: top; color: var(--color-text-secondary); line-height: 1.55; }.protocol-table th { color: var(--color-text-secondary); background: #f8f7fb; font-weight: 700; }.protocol-table td:first-child { color: var(--color-text-primary); }.protocol-table code { color: #6d28d9; font: 11.5px var(--font-mono); }.field-pin {
  display: inline-block;
  margin-left: 8px;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 12px;
  color: #d97706;
  background: rgba(217, 119, 6, 0.12);
  border: 1px solid rgba(217, 119, 6, 0.35);
}
.model-fixed-note {
  color: #d97706;
}
.field-required { display: inline-block; padding: 1px 6px; border-radius: 4px; color: #047857; background: #ecfdf5; font-size: 10px; font-weight: 700; }.field-required.optional { color: #64748b; background: #f1f5f9; }.section-note { margin: 9px 0 0; color: var(--color-text-muted); font-size: 12px; line-height: 1.65; }
.language-tabs { display: flex; gap: 2px; margin-bottom: 10px; border-bottom: 1px solid var(--color-border-light); }.language-tabs button { padding: 8px 13px; border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--color-text-muted); font: 600 12px var(--font-sans); cursor: pointer; }.language-tabs button:hover { color: #5b21b6; }.language-tabs button.active { border-bottom-color: #7c3aed; color: #6d28d9; }
.code-panel { overflow: hidden; border: 1px solid #2a2a3d; border-radius: 7px; background: #1e1e2e; }.code-head { display: flex; align-items: center; justify-content: space-between; min-height: 38px; padding: 0 11px 0 13px; color: #a6adc8; border-bottom: 1px solid rgba(255,255,255,.08); font-size: 11px; }.code-head button { padding: 4px 8px; border: 0; border-radius: 4px; background: rgba(255,255,255,.1); color: #cdd6f4; font: 600 11px var(--font-sans); cursor: pointer; }.code-head button:hover { background: rgba(255,255,255,.18); }.code-panel pre { margin: 0; padding: 14px 16px; overflow: auto; color: #cdd6f4; font: 12px/1.65 var(--font-mono); white-space: pre; }.code-panel.compact pre { padding: 12px 16px; }
.stream-callout { display: flex; gap: 9px; margin-top: 10px; padding: 9px 11px; border-left: 3px solid #93c5fd; background: #f8fbff; color: #475569; font-size: 12px; line-height: 1.6; }.stream-callout b { flex: 0 0 auto; color: #1d4ed8; }
.protocol-tips ul { margin: 0; padding-left: 20px; color: var(--color-text-secondary); font-size: 12.5px; line-height: 2; }
@media (max-width: 900px) { .text-protocol-docs { grid-template-columns: 1fr; overflow: hidden; }.protocol-nav { position: static; max-height: none; overflow: visible; border-right: 0; border-bottom: 1px solid var(--color-border-light); border-radius: 10px 10px 0 0; }.protocol-nav nav { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }.protocol-nav-item { padding: 9px; }.back-to-capabilities { display: none; }.protocol-content { padding: 24px 22px 32px; }.embedded .protocol-content { padding: 0 2px 8px; } }
@media (max-width: 640px) { .protocol-nav nav { grid-template-columns: 1fr; }.protocol-hero h2 { font-size: 23px; }.endpoint-row { width: 100%; }.endpoint-row code { flex: 1; }.protocol-content { padding: 20px 16px 28px; } }
</style>
