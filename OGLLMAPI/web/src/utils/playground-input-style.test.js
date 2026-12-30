import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const view = () => readFile(new URL('../views/Playground.vue', import.meta.url), 'utf8')

function cssBlock(source, selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const match = source.match(new RegExp(`${escaped}\\s*\\{[\\s\\S]*?\\n\\}`))
  return match?.[0] || ''
}

test('测试广场输入区使用透明底和悬浮输入框', async () => {
  const source = await view()
  const inputArea = cssBlock(source, '.input-area')
  const inputWrapper = cssBlock(source, '.input-wrapper')

  assert.match(inputArea, /border-top:\s*0/)
  assert.match(inputArea, /padding:\s*0 24px 8px/)
  assert.match(inputArea, /background:\s*transparent/)
  assert.doesNotMatch(inputArea, /background:\s*#fff/)
  assert.match(inputWrapper, /border-radius:\s*12px/)
  assert.match(inputWrapper, /box-shadow:/)
  assert.match(inputWrapper, /backdrop-filter:\s*blur\(8px\)/)
  assert.match(source, /\.input-wrapper:hover/)
  assert.match(source, /\.input-wrapper:focus-within/)
  assert.doesNotMatch(cssBlock(source, '.input-wrapper:focus-within'), /translateY/)
  assert.match(source, /prefers-reduced-motion:\s*reduce/)
})

test('异步图片模型在测试广场必须走 Responses 任务接口', async () => {
  const source = await view()

  assert.match(source, /const ASYNC_IMAGE_RESPONSE_PROFILES = new Set/)
  assert.match(source, /'kling_text2image'/)
  assert.match(source, /'dmx_responses_image'/)
  assert.match(source, /'vidu_text2image'/)
  assert.match(source, /usesAsyncImageResponseContract\(\)[\s\S]*withDeploymentPrefix\('\/v1\/responses'\)/)
  assert.doesNotMatch(source, /requestPath === '\/v1\/responses' && requestStyle === 'model_native'/)
})
