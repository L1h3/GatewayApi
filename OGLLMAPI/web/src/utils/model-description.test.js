import assert from 'node:assert/strict'
import { test } from 'node:test'
import { localizeModelDescription } from './model-description.js'

const model = {
  model_name: 'gpt-5.5',
  provider: 'OpenAI',
  category: 'chat',
}

test('keeps English model descriptions in English UI', () => {
  assert.equal(
    localizeModelDescription({ ...model, description: 'Frontier reasoning model.' }, 'en'),
    'Frontier reasoning model.',
  )
})

test('uses translated Chinese descriptions when available in English UI', () => {
  assert.equal(
    localizeModelDescription(
      { ...model, description: '中文介绍' },
      'en',
      () => 'Chinese description',
    ),
    'Chinese description',
  )
})

test('falls back to English copy when Chinese text cannot be translated', () => {
  assert.equal(
    localizeModelDescription({ ...model, description: '中文介绍' }, 'en', value => value),
    'gpt-5.5 is a chat model from OpenAI. Use it for conversation, reasoning, coding, and content generation.',
  )
})

test('falls back to Chinese copy for English descriptions in Chinese UI', () => {
  assert.equal(
    localizeModelDescription({ ...model, description: 'Frontier reasoning model.' }, 'zh'),
    'gpt-5.5 是由 OpenAI 提供的对话模型，适用于对话、推理、代码和内容生成。',
  )
})

test('uses localized empty states', () => {
  assert.equal(localizeModelDescription({ ...model, description: '' }, 'zh'), '暂无模型说明')
  assert.equal(localizeModelDescription({ ...model, description: '' }, 'en'), 'No model description available.')
})

test('fallback descriptions use model vendors instead of API adapter formats', () => {
  assert.equal(
    localizeModelDescription({
      model_name: 'bge-m3',
      provider: 'openai',
      category: 'embedding',
      description: '向量模型介绍',
    }, 'en', value => value),
    'bge-m3 is a embedding model from BAAI. Use it for semantic search, retrieval, clustering, and classification.',
  )

  assert.equal(
    localizeModelDescription({
      model_name: 'private-model',
      provider: 'openai',
      category: 'chat',
      description: 'Internal model.',
    }, 'zh'),
    'private-model 是对话模型，适用于对话、推理、代码和内容生成。',
  )
})
