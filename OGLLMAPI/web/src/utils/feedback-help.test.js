import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

test('帮助与反馈默认呈现 FAQ 而不是重型反馈列表', async () => {
  const source = await read('../views/FeedbackCenter.vue')

  assert.match(source, /帮助与反馈/)
  assert.match(source, /faqCategoryOptions/)
  assert.match(source, /filteredFaqItems/)
  assert.match(source, /常见问题/)
  assert.match(source, /如何完成第一次 API 调用？/)
  assert.match(source, /为什么有些模型不是按 Token 计费？/)
  assert.match(source, /图片或视频任务提交后，结果在哪里看？/)
  assert.match(source, /floating-feedback-btn/)
  assert.match(source, /const showAdminWorkbench = computed\(\(\) => canOpenAdminWorkbench\.value\)/)
  assert.doesNotMatch(source, /help-search-input/)
  assert.doesNotMatch(source, /faqSearch/)
  assert.doesNotMatch(source, /共 \$\{filteredFaqItems\.length\} 个问题/)
})

test('管理员反馈处理默认展开且工具栏保持轻量', async () => {
  const source = await read('../views/FeedbackCenter.vue')

  assert.match(source, /<section v-if="showAdminWorkbench" class="admin-workbench">/)
  assert.match(source, /admin-workbench-controls/)
  assert.doesNotMatch(source, /adminWorkbenchOpen/)
  assert.doesNotMatch(source, /admin-workbench-toggle/)
  assert.doesNotMatch(source, /toggleAdminWorkbench/)
  assert.doesNotMatch(source, /currentBox/)
  assert.doesNotMatch(source, /boxOptionsForView/)
  assert.doesNotMatch(source, />刷新</)
})

test('意见反馈弹窗只保留主题和描述并走自动路由', async () => {
  const source = await read('../views/FeedbackCenter.vue')
  const createDialog = source.slice(
    source.indexOf('<el-dialog v-model="createVisible"'),
    source.indexOf('<el-dialog v-model="replyVisible"')
  )
  const handleCreate = source.slice(
    source.indexOf('async function handleCreate()'),
    source.indexOf('function openReply')
  )

  assert.match(createDialog, /title="意见反馈"/)
  assert.match(createDialog, /反馈主题/)
  assert.match(createDialog, /问题描述/)
  assert.match(createDialog, /提交后系统会按你的账号角色自动转给对应管理员/)
  assert.doesNotMatch(createDialog, /接收对象/)
  assert.doesNotMatch(createDialog, /优先级/)

  assert.match(handleCreate, /target_user_id:\s*null/)
  assert.match(handleCreate, /target_user_ids:\s*\[\]/)
  assert.match(handleCreate, /priority:\s*'normal'/)
  assert.doesNotMatch(handleCreate, /请选择接收对象/)
})

test('导航与路由标题使用帮助与反馈', async () => {
  const [router, layout, zh, en] = await Promise.all([
    read('../router/index.js'),
    read('../views/Layout.vue'),
    read('../i18n/zh.js'),
    read('../i18n/en.js'),
  ])

  assert.match(router, /title: '帮助与反馈'/)
  assert.match(zh, /'nav\.feedbackCenter': '帮助与反馈'/)
  assert.match(zh, /'page\.feedbackCenter': '帮助与反馈'/)
  assert.match(en, /'nav\.feedbackCenter': 'Help & Feedback'/)
  assert.match(en, /'page\.feedbackCenter': 'Help & Feedback'/)
  assert.ok(
    layout.indexOf('to="/feedback"') > layout.indexOf('to="/my-invites"'),
    '帮助与反馈入口应排在我的邀请之后'
  )
})
