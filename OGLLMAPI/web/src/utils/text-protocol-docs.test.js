import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('文本协议在模型能力文档中直接切换右侧内容，不再打开独立页面', async () => {
  const apiDocs = await read('../views/ApiDocs.vue')
  const capabilityDocs = await read('../components/CapabilityDocs.vue')

  assert.doesNotMatch(apiDocs, /TextProtocolDocs/)
  assert.doesNotMatch(apiDocs, /docsMode\.value = 'text-protocol'/)
  assert.match(capabilityDocs, /<TextProtocolDocs/)
  assert.match(capabilityDocs, /:initial-protocol="selectedProtocol"/)
})

test('独立文本协议文档覆盖三种调用格式及关键说明', async () => {
  const source = await read('../components/TextProtocolDocs.vue')

  assert.match(source, /OpenAI 兼容对话接口/)
  assert.match(source, /Claude Messages 接口/)
  assert.match(source, /Gemini generateContent 接口/)
  assert.match(source, /接口地址与认证/)
  assert.match(source, /请求字段/)
  assert.match(source, /调用示例/)
  assert.match(source, /成功响应/)
  assert.match(source, /平台会根据模型绑定、渠道可用性和协议适配规则完成内部路由/)
  assert.match(source, /请勿在请求中填写供应商地址、供应商密钥或渠道内部模型名/)
  assert.match(source, /%3AgenerateContent/)
  assert.match(source, /%3AstreamGenerateContent/)
  assert.match(source, /x-api-key/)
  assert.match(source, /<div class="endpoint-row"><b>POST<\/b><code>{{ activeProtocol\.endpoint }}<\/code><\/div>/)
  assert.match(source, /复制代码/)
  assert.doesNotMatch(source, /copy\(activeProtocol\.endpoint\)/)
  assert.doesNotMatch(source, /DMX|doc\.dmxapi\.cn/)
})

test('文本协议文档提供访问性状态及按协议选择能力', async () => {
  const source = await read('../components/TextProtocolDocs.vue')

  assert.match(source, /:class="\{ embedded \}"/)
  assert.match(source, /v-if="!embedded"/)
  assert.match(source, /:aria-current="currentProtocol === protocol.id \? 'page' : undefined"/)
  assert.match(source, /@click="currentProtocol = protocol.id"/)
  assert.match(source, /@click="languageId = language.id"/)
})
