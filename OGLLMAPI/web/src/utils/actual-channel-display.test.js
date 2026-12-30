import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const view = name => readFile(new URL(`../views/${name}`, import.meta.url), 'utf8')

test('Task Center reserves actual channel details for super administrators', async () => {
  const source = await view('TaskCenter.vue')

  assert.match(source, /userStore\.isSuperAdmin/)
  assert.match(source, /actual_channel_name/)
  assert.match(source, /实际渠道/)
  assert.match(source, /userStore\.isSuperAdmin && previewMedia\.channel/)
  assert.match(source, /channel:\s*userStore\.isSuperAdmin \? \(row\.actual_channel_name \|\| ''\) : ''/)
})

test('Task Center gives manual refresh visible feedback', async () => {
  const source = await view('TaskCenter.vue')
  const toolbarArea = source.match(/<div class="task-toolbar">[\s\S]*?<\/div>/)?.[0] || ''
  const styleArea = source.match(/<style scoped>[\s\S]*?<\/style>/)?.[0] || ''

  assert.match(toolbarArea, /class="btn-ghost refresh-button"/)
  assert.match(toolbarArea, /:disabled="refreshing"/)
  assert.match(toolbarArea, /@click="refreshTaskLists\(\{ manual: true \}\)"/)
  assert.match(toolbarArea, /刷新中\.\.\./)
  assert.match(source, /const refreshing = ref\(false\)/)
  assert.match(source, /const refreshTaskLists = async \(options = \{\}\) =>/)
  assert.match(source, /const \{ manual = false \} = options/)
  assert.match(source, /if \(manual && refreshing\.value\) return/)
  assert.match(source, /ElMessage\.success\('已刷新'\)/)
  assert.match(styleArea, /\.refresh-button\s*\{[\s\S]*min-width:\s*72px;/)
  assert.match(styleArea, /\.btn-ghost:disabled/)
})

test('Task Center keeps successful video rows compact', async () => {
  const source = await view('TaskCenter.vue')
  const tableArea = source.match(/<table[\s\S]*?<\/table>/)?.[0] || ''

  assert.doesNotMatch(tableArea, /<video/)
  assert.doesNotMatch(tableArea, /结果来源/)
  assert.doesNotMatch(tableArea, /链接可能过期/)
  assert.doesNotMatch(tableArea, /平台仅保留/)
  assert.match(source, /previewMediaTask/)
})

test('Task Center keeps media result actions inside the preview dialog', async () => {
  const source = await view('TaskCenter.vue')
  const tableArea = source.match(/<table[\s\S]*?<\/table>/)?.[0] || ''
  const dialogArea = source.match(/<el-dialog[\s\S]*?<\/el-dialog>/)?.[0] || ''
  const styleArea = source.match(/<style scoped>[\s\S]*?<\/style>/)?.[0] || ''

  assert.match(tableArea, /canPreviewTaskResult\(row\)/)
  assert.match(tableArea, /previewMediaTask\(row\)/)
  assert.match(tableArea, />查看<\/button>/)
  assert.doesNotMatch(tableArea, />下载<\/a>/)
  assert.doesNotMatch(tableArea, />预览<\/button>/)
  assert.doesNotMatch(tableArea, /查看结果/)
  assert.match(dialogArea, /图片预览/)
  assert.match(dialogArea, /<img/)
  assert.match(dialogArea, /<video/)
  assert.match(dialogArea, /新窗口打开/)
  assert.match(dialogArea, /下载/)
  assert.match(dialogArea, /v-if="previewMedia\.kind === 'error'" class="preview-media-title"/)
  assert.match(dialogArea, /preview-footer-title/)
  assert.match(dialogArea, /preview-footer-actions/)
  assert.match(styleArea, /:deep\(\.media-preview-dialog \.el-dialog__footer\)\s*\{[\s\S]*text-align:\s*left;/)
  assert.match(styleArea, /\.preview-footer\s*\{[\s\S]*width:\s*100%;/)
  assert.match(styleArea, /\.preview-footer-title\s*\{[\s\S]*flex:\s*1 1 auto;[\s\S]*max-width:\s*none;/)
})

test('Task Center moves failed media errors into the preview dialog', async () => {
  const source = await view('TaskCenter.vue')
  const resultCellArea = source.match(/<td class="result-cell">[\s\S]*?<\/td>/)?.[0] || ''
  const dialogArea = source.match(/<el-dialog[\s\S]*?<\/el-dialog>/)?.[0] || ''

  assert.match(resultCellArea, /canPreviewTaskResult\(row\)/)
  assert.match(resultCellArea, /previewMediaTask\(row\)/)
  assert.doesNotMatch(resultCellArea, /summarizeTaskError\(row\)/)
  assert.match(source, /function hasTaskErrorPreview\(/)
  assert.match(source, /if \(hasTaskErrorPreview\(row\)\)/)
  assert.match(source, /kind: 'error'/)
  assert.match(dialogArea, /失败详情/)
  assert.match(dialogArea, /previewMedia\.kind === 'error'/)
  assert.match(dialogArea, /错误详情/)
})

test('Task Center balances history table result and action columns', async () => {
  const source = await view('TaskCenter.vue')
  const styleArea = source.match(/<style scoped>[\s\S]*?<\/style>/)?.[0] || ''

  assert.match(source, /<th class="result-header">结果<\/th>/)
  assert.match(source, /<td class="actions-cell">/)
  assert.match(styleArea, /\.task-table-super-admin \.col-result \{ width: 9%; \}/)
  assert.match(styleArea, /\.task-table-super-admin \.col-actions \{ width: 11%; \}/)
  assert.match(styleArea, /\.task-table-admin \.col-result \{ width: 9%; \}/)
  assert.match(styleArea, /\.task-table-basic \.col-result \{ width: 12%; \}/)
  assert.match(styleArea, /\.result-cell \{[\s\S]*min-width: 88px;[\s\S]*text-align: center;/)
  assert.match(styleArea, /\.media-result-actions \{[\s\S]*justify-content: center;/)
  assert.match(styleArea, /\.action-group \{[\s\S]*justify-content: center;[\s\S]*min-width: 0;/)
})

test('Task Center leaves billing details to usage records instead of task rows', async () => {
  const source = await view('TaskCenter.vue')
  const tableArea = source.match(/<table[\s\S]*?<\/table>/)?.[0] || ''
  const runningSection = source.match(/<section v-if="activeTaskCards\.length" class="running-task-section"[\s\S]*?<\/section>/)?.[0] || ''

  assert.doesNotMatch(tableArea, /<th class="right">费用<\/th>/)
  assert.doesNotMatch(tableArea, /col-charge/)
  assert.doesNotMatch(tableArea, /taskChargeDisplay\(row\)/)
  assert.doesNotMatch(tableArea, /row\.charge > 0 \? '¥' \+ row\.charge\.toFixed\(4\) : '--'/)
  assert.doesNotMatch(runningSection, /taskChargeDisplay\(row\)/)
  assert.doesNotMatch(source, /function taskChargeDisplay\(row\)/)
})

test('Task Center keeps history table square and centers table fields', async () => {
  const source = await view('TaskCenter.vue')
  const tableArea = source.match(/<table[\s\S]*?<\/table>/)?.[0] || ''
  const styleArea = source.match(/<style scoped>[\s\S]*?<\/style>/)?.[0] || ''

  assert.match(tableArea, /task-table-centered/)
  assert.match(styleArea, /\.history-card\s*\{[\s\S]*border-radius:\s*0;/)
  assert.match(styleArea, /\.history-card \.table-card\s*\{[\s\S]*border-radius:\s*0;/)
  assert.match(styleArea, /\.task-table-centered th,\s*\.task-table-centered td\s*\{[\s\S]*text-align:\s*center;/)
  assert.match(styleArea, /\.task-table-centered \.right\s*\{[\s\S]*text-align:\s*center;/)
})

test('Task Center keeps worker diagnostics actionable for stuck media tasks', async () => {
  const source = await view('TaskCenter.vue')

  assert.match(source, /后台处理暂未开始/)
  assert.match(source, /后台处理可能中断/)
  assert.match(source, /worker/i)
})

test('Task Center presents async media task types in Chinese', async () => {
  const source = await view('TaskCenter.vue')
  const typeOptions = source.match(/const taskTypeOptions = \[[\s\S]*?\]/)?.[0] || ''

  assert.match(typeOptions, /value: 'image', label: '图片'/)
  assert.doesNotMatch(typeOptions, /value: 'batch'/)
  assert.match(source, /image: '图片'/)
})

test('Task Center hides active task area when there are no active cards', async () => {
  const source = await view('TaskCenter.vue')
  const runningSection = source.match(/<section v-if="activeTaskCards\.length" class="running-task-section"[\s\S]*?<\/section>/)?.[0] || ''
  const tableArea = source.match(/<table[\s\S]*?<\/table>/)?.[0] || ''

  assert.match(source, /const runningTasks = computed/)
  assert.match(source, /const activeTaskCards = computed/)
  assert.match(source, /const historyTasks = computed/)
  assert.match(runningSection, /v-if="activeTaskCards\.length"/)
  assert.match(runningSection, /v-for="row in activeTaskCards"/)
  assert.doesNotMatch(runningSection, /v-if="!activeTaskCards\.length"/)
  assert.doesNotMatch(source, /暂无进行中的任务/)
  assert.match(tableArea, /v-for="row in historyTasks"/)
  assert.doesNotMatch(tableArea, /v-for="row in tasks"/)
  assert.doesNotMatch(source, /history-status-tabs/)
})

test('Task Center keeps active task cards calm while polling', async () => {
  const source = await view('TaskCenter.vue')
  const runningSection = source.match(/<section v-if="activeTaskCards\.length" class="running-task-section"[\s\S]*?<\/section>/)?.[0] || ''

  assert.match(runningSection, /<h3 class="section-title">进行中的任务<\/h3>/)
  assert.doesNotMatch(runningSection, /section-desc/)
  assert.doesNotMatch(runningSection, /cancelTask\(row\)/)
  assert.doesNotMatch(runningSection, /summarizeDiagnostic\(row\)/)
  assert.doesNotMatch(runningSection, /isRecoverableVideoDiagnostic\(row\)/)
})

test('Task Center polls active tasks without refreshing history until reviewed', async () => {
  const source = await view('TaskCenter.vue')
  const runningSection = source.match(/<section v-if="activeTaskCards\.length" class="running-task-section"[\s\S]*?<\/section>/)?.[0] || ''
  const pollingArea = source.match(/const startPolling[\s\S]*?const stopPolling/)?.[0] || ''

  assert.match(source, /const activeTasks = ref\(\[\]\)/)
  assert.match(source, /const settledTaskStatuses = new Set\(\['success', 'failed', 'cancelled'\]\)/)
  assert.match(source, /const runningTasks = computed\(\(\) => activeTasks\.value\.filter\(isActiveTask\)\)/)
  assert.match(source, /const settledTaskNotices = computed\(\(\) => activeTasks\.value\.filter\(isSettledTask\)\)/)
  assert.match(source, /const historyTasks = computed\(\(\) => tasks\.value\.filter\(row => !isActiveTask\(row\)\)/)
  assert.match(source, /const loadActiveTasks = async/)
  assert.match(source, /const pollActiveTasks = async/)
  assert.match(source, /const reviewSettledTask = async/)
  assert.match(runningSection, /reviewSettledTask\(row\)/)
  assert.match(runningSection, /v-if="isSettledTask\(row\)"/)
  assert.match(runningSection, />查看<\/button>/)
  assert.match(pollingArea, /pollActiveTasks\(\)/)
  assert.doesNotMatch(pollingArea, /loadTasks\(\)/)
})

test('Task Center dismisses completed active cards after the preview dialog closes', async () => {
  const source = await view('TaskCenter.vue')
  const dialogOpenArea = source.match(/<el-dialog[\s\S]*?>/)?.[0] || ''
  const reviewArea = source.match(/const reviewSettledTask = async[\s\S]*?const deleteTask = async/)?.[0] || ''

  assert.match(dialogOpenArea, /@closed="handlePreviewDialogClosed"/)
  assert.match(source, /const previewReviewedTaskId = ref\(''\)/)
  assert.match(source, /const dismissSettledTask = async/)
  assert.match(source, /const handlePreviewDialogClosed = async/)
  assert.match(reviewArea, /previewReviewedTaskId\.value = task\.id[\s\S]*previewMediaTask\(task\)/)
  assert.doesNotMatch(reviewArea, /dismissedSettledTaskIds\.add\(task\.id\)[\s\S]*previewMediaTask\(task\)/)
})

test('Playground displays preserved actual channel details for super administrators', async () => {
  const source = await view('Playground.vue')

  assert.match(source, /userStore\.isSuperAdmin/)
  assert.match(source, /actual_channel_name/)
  assert.match(source, /实际渠道/)
  assert.doesNotMatch(source, /output_text:\s*JSON\.stringify\(\{[\s\S]{0,300}?actual_channel_name/)
  assert.match(source, /storeGeneratedVideoArtifact\(item\.runId, data\.result_url, data\.result_data \|\| \{\}/)
})

test('Playground keeps bottom helper cards aligned across side panels', async () => {
  const source = await view('Playground.vue')

  assert.match(source, /\.config-panel\s*\{[\s\S]*padding:\s*18px 20px 8px/)
  assert.match(source, /\.storage-note\s*\{[\s\S]*flex:\s*0 0 auto/)
  assert.match(source, /\.compliance-note\s*\{[\s\S]*margin-top:\s*auto/)
  assert.match(source, /\.compliance-note\s*\{[\s\S]*flex:\s*0 0 auto/)
})

test('Playground sends model-native image contracts through the Responses task flow', async () => {
  const source = await view('Playground.vue')

  assert.match(source, /function usesAsyncImageResponseContract\(/)
  assert.match(source, /function buildImageResponsesRequestBody\(/)
  assert.match(source, /function startImageResponsePoll\(/)
  assert.match(source, /usesAsyncImageResponseContract\(\)[\s\S]*withDeploymentPrefix\('\/v1\/responses'\)/)
  assert.match(source, /withDeploymentPrefix\('\/v1\/images\/generations'\)/)
})

test('Usage page reserves channel tags for super administrators', async () => {
  const source = await view('Usage.vue')

  assert.match(source, /userStore\.isSuperAdmin && row\.actual_channel_name/)
  assert.match(source, /usage-channel-tag/)
  assert.match(source, /实际渠道/)
})

test('Usage summary hides token consumption and success-rate overview cards', async () => {
  const source = await view('Usage.vue')
  const summaryArea = source.match(/<!-- Summary Cards -->[\s\S]*?<div class="table-card">/)?.[0] || ''
  const headerArea = source.match(/<div class="page-header">[\s\S]*?<\/div>\s*<\/div>/)?.[0] || ''

  assert.doesNotMatch(headerArea, /Token 消耗/)
  assert.doesNotMatch(summaryArea, /<span class="metric-label">成功率<\/span>/)
  assert.doesNotMatch(summaryArea, /<span class="metric-label">总 Token<\/span>/)
  assert.match(summaryArea, /<span class="metric-label">平均总耗时<\/span>/)
})

test('Usage success table centers spend, duration, and time columns', async () => {
  const source = await view('Usage.vue')
  const tableArea = source.match(/<table[^>]*class="data-table usage-success-table"[^>]*>[\s\S]*?<\/table>/)?.[0] || ''
  const latencyStyle = source.match(/\.latency-badge\s*\{[\s\S]*?\}/)?.[0] || ''

  assert.match(tableArea, /<th class="center">\{\{ userStore\.isSuperAdmin \? '收入 \/ 成本' : '消耗' \}\}<\/th>/)
  assert.match(tableArea, /<th class="center">总耗时<\/th>/)
  assert.match(tableArea, /<th class="center">时间<\/th>/)
  assert.match(tableArea, /<td class="center">\s*<div class="usage-charge-cell">/)
  assert.match(tableArea, /<td class="center">\s*<span class="latency-badge">/)
  assert.match(tableArea, /<td class="center">\s*<span class="cell-muted usage-time-text">/)
  assert.match(latencyStyle, /justify-content:\s*center;/)
})

test('Usage failure insights live in a drawer opened from the table header', async () => {
  const source = await view('Usage.vue')
  const firstScreenBeforeTable = source.match(/<!-- Summary Cards -->[\s\S]*?<div class="table-card">/)?.[0] || ''
  const insightDrawer = source.match(/<el-drawer v-model="insightDrawerVisible" title="异常分析"[\s\S]*?<\/el-drawer>/)?.[0] || ''
  const tableHeaderActions = source.match(/<div class="table-header-actions">[\s\S]*?<\/div>/)?.[0] || ''
  const activeInsightStyle = source.match(/\.insight-trigger\.active\s*\{[\s\S]*?\}/)?.[0] || ''

  assert.doesNotMatch(firstScreenBeforeTable, /主要错误分类/)
  assert.doesNotMatch(firstScreenBeforeTable, /失败最多模型/)
  assert.doesNotMatch(source, /class="insight-grid"/)
  assert.match(source, /class="insight-trigger"[\s\S]*@click="showErrorInsights"/)
  assert.doesNotMatch(tableHeaderActions, /成功 \${totalCount} 条/)
  assert.doesNotMatch(tableHeaderActions, /失败 \${failedTotalCount} 条/)
  assert.match(activeInsightStyle, /color:\s*var\(--color-primary\);/)
  assert.doesNotMatch(activeInsightStyle, /#dc2626/)
  assert.match(source, /const failureInsightCount = computed/)
  assert.match(source, /function showErrorInsights\(\)/)
  assert.match(insightDrawer, /主要错误分类/)
  assert.match(insightDrawer, /失败最多模型/)
})

test('Usage page uses natural period tabs and removes advanced filter entry', async () => {
  const [source, filters] = await Promise.all([
    view('Usage.vue'),
    readFile(new URL('./usage-filters.js', import.meta.url), 'utf8'),
  ])

  assert.match(source, /days: 'all'/)
  assert.match(filters, /\{ value: 'today', label: '今日' \}/)
  assert.match(filters, /\{ value: 'week', label: '本周' \}/)
  assert.match(filters, /\{ value: 'month', label: '本月' \}/)
  assert.match(filters, /\{ value: 'all', label: '全部' \}/)
  assert.doesNotMatch(source, /高级筛选/)
  assert.doesNotMatch(source, /showAdvancedFilter/)
  assert.doesNotMatch(source, /filter-panel/)
})

test('Usage failure table keeps repeated status details in the drawer', async () => {
  const source = await view('Usage.vue')
  const failedTable = source.match(/<div v-show="activeTab === 'failed'"[\s\S]*?<div v-if="activeTab === 'failed'/)?.[0] || ''

  assert.match(failedTable, /<th>失败阶段<\/th>/)
  assert.match(failedTable, /<th>错误信息<\/th>/)
  assert.doesNotMatch(failedTable, /<th>退款<\/th>/)
  assert.doesNotMatch(failedTable, /<th>终态<\/th>/)
  assert.doesNotMatch(failedTable, /<th class="center">状态<\/th>/)
})

test('Usage success table leaves billing unit details to the drawer', async () => {
  const source = await view('Usage.vue')
  const successTable = source.match(/<div v-show="activeTab === 'success'"[\s\S]*?<div v-if="activeTab === 'success'/)?.[0] || ''

  assert.doesNotMatch(successTable, /<th class="center">Token<\/th>/)
  assert.doesNotMatch(successTable, /<th class="center">状态<\/th>/)
  assert.doesNotMatch(successTable, /row\.prompt_tokens/)
  assert.match(source, /<div class="detail-section-title">计费用量<\/div>/)
  assert.doesNotMatch(source, /<div class="detail-section-title">Token 用量<\/div>/)
  assert.match(source, /billingModeText/)
  assert.match(source, /isSecondBilling/)
  assert.match(source, /billedSecondsText/)
  assert.match(source, /billedRequestsText/)
})
