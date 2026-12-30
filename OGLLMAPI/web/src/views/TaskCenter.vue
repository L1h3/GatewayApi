<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">任务中心</h2>
        <p class="page-desc">管理视频和图片等异步媒体任务</p>
      </div>
      <div class="task-toolbar">
        <DarkSelect v-model="taskType" :options="taskTypeOptions" placeholder="全部类型" style="width:120px" :filterable="false" @change="handleFilterChange" />
        <DarkSelect v-model="taskStatus" :options="taskStatusOptions" placeholder="全部状态" style="width:100px" :filterable="false" @change="handleFilterChange" />
        <button class="btn-ghost refresh-button" :disabled="refreshing" :aria-busy="refreshing ? 'true' : 'false'" @click="refreshTaskLists({ manual: true })">
          {{ refreshing ? '刷新中...' : '刷新' }}
        </button>
      </div>
    </div>

    <section v-if="activeTaskCards.length" class="running-task-section">
      <div class="section-title-row">
        <div>
          <h3 class="section-title">进行中的任务</h3>
        </div>
      </div>
      <TransitionGroup name="task-card-fade" tag="div" class="running-card-grid">
        <article v-for="row in activeTaskCards" :key="row.id" class="running-task-card" :class="{ 'is-settled': isSettledTask(row) }">
          <div class="running-card-head">
            <div class="running-title-group">
              <code class="running-model">{{ row.model_name || row.action || '--' }}</code>
              <div class="running-tags">
                <span class="tech-badge compact-badge" :class="typeBadgeClass(row.task_type)">
                  <i class="badge-dot"></i>{{ typeLabel(row.task_type) }}
                </span>
                <span v-if="userStore.isSuperAdmin && row.actual_channel_name" class="task-chip">{{ row.actual_channel_name }}</span>
              </div>
            </div>
            <span class="tech-badge" :class="statusBadgeClass(row.status)">
              <i class="badge-dot"></i>{{ statusLabel(row.status) }}
            </span>
          </div>
          <div class="running-card-meta">
            <span v-if="userStore.isAdmin" :title="ownerTitle(row)">{{ row.username || '未知用户' }}</span>
            <span>提交于 {{ formatTime(row.created_at) }}</span>
          </div>
          <div
            v-if="isSettledTask(row)"
            :class="row.status === 'success' ? 'running-diagnostic' : 'running-warning'"
          >
            {{ settledTaskNoticeText(row) }}
          </div>
          <div v-if="isSettledTask(row)" class="running-card-actions">
            <button class="btn-ghost" @click="reviewSettledTask(row)">查看</button>
          </div>
        </article>
      </TransitionGroup>
    </section>

    <div class="tech-card history-card">
      <div class="history-card-head">
        <h3 class="section-title">历史记录</h3>
      </div>
      <div class="card-body">
        <div class="table-card">
          <table :class="['data-table', 'task-table-centered', userStore.isAdmin ? 'task-table-admin' : 'task-table-basic', userStore.isSuperAdmin ? 'task-table-super-admin' : '']">
            <colgroup>
              <col v-if="userStore.isAdmin" class="col-owner">
              <col class="col-model">
              <col v-if="userStore.isSuperAdmin" class="col-channel">
              <col class="col-type">
              <col class="col-status">
              <col class="col-time">
              <col class="col-result">
              <col class="col-actions">
            </colgroup>
            <thead>
              <tr>
                <th v-if="userStore.isAdmin">提交用户</th>
                <th>模型</th>
                <th v-if="userStore.isSuperAdmin">实际渠道</th>
                <th>类型</th>
                <th>状态</th>
                <th>创建时间</th>
                <th class="result-header">结果</th>
                <th class="actions-header"></th>
              </tr>
            </thead>
            <tbody>
              <template v-if="loading && !tasks.length">
                <tr v-for="idx in 6" :key="`skeleton-${idx}`" class="data-row">
                  <td :colspan="tableColspan">
                    <div :class="['task-skeleton', userStore.isAdmin ? 'is-admin' : '', userStore.isSuperAdmin ? 'is-super-admin' : '']">
                      <span v-if="userStore.isAdmin" class="task-skeleton-chip w-14"></span>
                      <span class="task-skeleton-chip w-18"></span>
                      <span v-if="userStore.isSuperAdmin" class="task-skeleton-chip w-14"></span>
                      <span class="task-skeleton-chip w-10"></span>
                      <span class="task-skeleton-chip w-10"></span>
                      <span class="task-skeleton-chip w-16"></span>
                      <span class="task-skeleton-chip w-28"></span>
                      <span class="task-skeleton-chip w-8"></span>
                    </div>
                  </td>
                </tr>
              </template>
              <tr v-for="row in historyTasks" :key="row.id" class="data-row">
                <td v-if="userStore.isAdmin">
                  <div class="owner-cell">
                    <span class="cell-name owner-name" :title="ownerTitle(row)">{{ row.username || '未知用户' }}</span>
                    <span v-if="ownerSubtitle(row)" class="owner-meta" :title="ownerSubtitle(row)">{{ ownerSubtitle(row) }}</span>
                  </div>
                </td>
                <td><code class="cell-code">{{ row.model_name || row.action || '--' }}</code></td>
                <td v-if="userStore.isSuperAdmin"><span class="cell-name">{{ row.actual_channel_name || '--' }}</span></td>
                <td><span class="tech-badge" :class="typeBadgeClass(row.task_type)"><i class="badge-dot"></i>{{ typeLabel(row.task_type) }}</span></td>
                <td>
                  <span class="tech-badge" :class="statusBadgeClass(row.status)">
                    <i class="badge-dot"></i>
                    {{ statusLabel(row.status) }}
                  </span>
                </td>
                <td><span class="cell-time">{{ formatTime(row.created_at) }}</span></td>
                <td class="result-cell">
                  <template v-if="canPreviewTaskResult(row)">
                    <div class="media-result-actions">
                      <button class="cell-link-button" type="button" @click="previewMediaTask(row)">查看</button>
                      <div v-if="row.localCacheError && !row.browserLocalCached" class="cell-warning">{{ row.localCacheError }}</div>
                    </div>
                  </template>
                  <template v-else-if="row.result_url">
                    <a :href="row.result_url" target="_blank" rel="noopener noreferrer" class="cell-link">查看</a>
                  </template>
                  <template v-else>
                    <div>
                      <span class="cell-muted">{{ row.status === 'running' ? '生成中...' : '--' }}</span>
                      <div
                        v-if="row.task_type === 'video' && row.result_diagnostic"
                        :class="isRecoverableVideoDiagnostic(row) ? 'cell-debug' : 'cell-warning'"
                      >
                        {{ summarizeDiagnostic(row) }}
                      </div>
                      <div v-if="row.task_type === 'video' && (row.poll_failures || row.last_polled_at)" class="cell-debug">
                        <span v-if="row.poll_failures">失败 {{ row.poll_failures }} 次</span>
                        <span v-if="row.last_polled_at">{{ row.poll_failures ? ' · ' : '' }}轮询于 {{ formatTime(row.last_polled_at) }}</span>
                      </div>
                    </div>
                  </template>
                </td>
                <td class="actions-cell">
                  <div class="action-group">
                    <button class="btn-ghost" @click="deleteTask(row)">删除</button>
                  </div>
                </td>
              </tr>
              <tr v-if="loadError && !loading && !tasks.length">
                <td :colspan="tableColspan" class="table-empty">{{ loadError }}</td>
              </tr>
              <tr v-if="!historyTasks.length && !loading && !loadError">
                <td :colspan="tableColspan" class="table-empty">暂无历史记录</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="table-footer">
          <div class="cell-muted">共 {{ total }} 条任务</div>
          <el-pagination
            background
            layout="prev, pager, next"
            :current-page="page"
            :page-size="pageSize"
            :total="total"
            @current-change="handlePageChange"
          />
        </div>
      </div>
    </div>

    <el-dialog
      v-model="previewDialogVisible"
      :title="previewMedia.kind === 'error' ? '失败详情' : (previewMedia.kind === 'image' ? '图片预览' : '视频预览')"
      width="720px"
      class="media-preview-dialog"
      destroy-on-close
      @closed="handlePreviewDialogClosed"
    >
      <div class="preview-media-panel">
        <div v-if="previewMedia.kind === 'error'" class="preview-media-title">{{ previewMedia.title }}</div>
        <img
          v-if="previewDialogVisible && previewMedia.kind === 'image' && previewMedia.url"
          :src="previewMedia.url"
          class="dialog-image"
          alt="任务结果图片"
          @error="handlePreviewMediaError"
        >
        <video
          v-else-if="previewDialogVisible && previewMedia.kind === 'video' && previewMedia.url"
          :src="previewMedia.url"
          controls
          preload="metadata"
          class="dialog-video"
          @error="handlePreviewMediaError"
        />
        <div v-else-if="previewMedia.kind === 'error'" class="dialog-error-panel">
          <div class="dialog-error-summary">{{ previewMedia.error }}</div>
          <div class="dialog-error-meta">
            <span v-if="previewMedia.status">状态：{{ previewMedia.status }}</span>
            <span v-if="userStore.isSuperAdmin && previewMedia.channel">渠道：{{ previewMedia.channel }}</span>
            <span v-if="previewMedia.createdAt">提交时间：{{ previewMedia.createdAt }}</span>
          </div>
          <div v-if="previewMedia.detail" class="dialog-error-detail">
            <div class="dialog-error-label">错误详情</div>
            <pre>{{ previewMedia.detail }}</pre>
          </div>
        </div>
        <div v-if="previewMedia.kind !== 'error' && previewMedia.error" class="cell-warning">{{ previewMedia.error }}</div>
      </div>
      <template v-if="previewMedia.link" #footer>
        <div class="preview-footer">
          <div class="preview-media-title preview-footer-title">{{ previewMedia.title }}</div>
          <div class="preview-footer-actions">
            <a :href="previewMedia.link" target="_blank" rel="noopener noreferrer" class="cell-link">新窗口打开</a>
            <a :href="previewMedia.link" :download="previewMedia.fileName" class="cell-link">
              下载{{ previewMedia.kind === 'image' ? '图片' : '视频' }}
            </a>
          </div>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DarkSelect from '../components/DarkSelect.vue'
import { getAdminTasks, getAdminTask, deleteAdminTask, downloadBrowserLocalTaskVideo, createPlaygroundArtifact } from '../api'
import { useUserStore } from '../stores/user'
import { formatServerDateTime } from '../utils/datetime'
import {
  blobToObjectUrl,
  compactLocalVideoArtifacts,
  deleteLocalArtifactBlob,
  fetchBlobSafely,
  getLocalArtifactBlob,
  listLocalArtifactsByRun,
  putLocalArtifactBlob,
} from '../utils/playground-local-store'
import { resolveDeploymentUrl } from '../utils/deployment-url'

const taskTypeOptions = [
  { value: '', label: '全部' },
  { value: 'video', label: '视频' },
  { value: 'image', label: '图片' },
]

const taskStatusOptions = [
  { value: '', label: '全部' },
  { value: 'pending', label: '等待中' },
  { value: 'running', label: '运行中' },
  { value: 'success', label: '已完成' },
  { value: 'failed', label: '失败' },
  { value: 'cancelled', label: '已取消' },
]

const loading = ref(false)
const refreshing = ref(false)
const tasks = ref([])
const activeTasks = ref([])
const taskType = ref('')
const taskStatus = ref('')
const pollInterval = ref(null)
const loadError = ref('')
const page = ref(1)
const pageSize = 20
const total = ref(0)
const userStore = useUserStore()
const balanceSyncSignature = ref('')
const balanceSyncTimers = []
const localVideoObjectUrls = []
const tableColspan = computed(() => userStore.isSuperAdmin ? 8 : (userStore.isAdmin ? 7 : 6))
const activeTaskStatuses = new Set(['pending', 'running'])
const settledTaskStatuses = new Set(['success', 'failed', 'cancelled'])
const isActiveTask = row => activeTaskStatuses.has(row?.status)
const isSettledTask = row => settledTaskStatuses.has(row?.status)
const runningTasks = computed(() => activeTasks.value.filter(isActiveTask))
const settledTaskNotices = computed(() => activeTasks.value.filter(isSettledTask))
const activeTaskCards = computed(() => [...runningTasks.value, ...settledTaskNotices.value])
const historyTasks = computed(() => tasks.value.filter(row => !isActiveTask(row)))
const dismissedSettledTaskIds = new Set()
const autoCacheAttemptedKeys = new Set()
const autoCacheInFlightKeys = new Set()
const MAX_AUTO_BROWSER_CACHE_PER_LOAD = 3
const ACTIVE_TASK_POLL_LIMIT = 100
const previewDialogVisible = ref(false)
const previewMedia = ref(emptyPreviewMedia())
const previewReviewedTaskId = ref('')
let activeTaskRequestSeq = 0

const statusLabel = s => ({ success: '已完成', failed: '失败', cancelled: '已取消', running: '运行中', pending: '等待中' }[s] || s)
const typeLabel = s => ({ video: '视频', image: '图片', midjourney: 'MJ', image_edit: '图片', batch: '批处理' }[s] || s)

function statusBadgeClass(s) {
  return { success: 'badge-green', failed: 'badge-rose', running: 'badge-amber', pending: 'badge-muted', cancelled: 'badge-muted' }[s] || 'badge-muted'
}

function typeBadgeClass(s) {
  return { video: 'badge-purple', image: 'badge-amber', midjourney: 'badge-blue', image_edit: 'badge-amber', batch: 'badge-blue' }[s] || 'badge-purple'
}

function formatTime(iso) {
  return formatServerDateTime(iso) || '--'
}

function ownerSubtitle(row) {
  if (!row) return ''
  if (userStore.isSuperAdmin && row.org_name) return row.org_name
  return row.user_email || row.user_id || ''
}

function ownerTitle(row) {
  if (!row) return ''
  return [row.username || '未知用户', row.user_email, row.org_name].filter(Boolean).join(' · ')
}

function taskMatchesTypeFilter(row) {
  return !taskType.value || row?.task_type === taskType.value
}

function taskCreatedTimestamp(row) {
  const timestamp = Date.parse(row?.created_at || '')
  return Number.isFinite(timestamp) ? timestamp : 0
}

function mergeTaskRows(rows = []) {
  const byId = new Map()
  for (const row of rows) {
    if (!row?.id) continue
    byId.set(row.id, row)
  }
  return Array.from(byId.values()).sort((a, b) => taskCreatedTimestamp(b) - taskCreatedTimestamp(a))
}

async function prepareTaskRows(rows = []) {
  const normalized = mergeTaskRows(rows.map(normalizeTask))
  await hydrateBrowserLocalVideoState(normalized)
  return normalized
}

function shouldShowStorageStatus(row) {
  if (!row || row.task_type !== 'video' || !row.storageStatus) return false
  if (row.isBrowserLocalStorage) return true
  if (row.storage_backend === 'minio') return false
  if (row.storageStatus === 'minio') return false
  return displayStorageStatus(row.storageStatus) !== '平台对象存储'
}

function simplifyErrorText(text) {
  if (!text) return ''
  let message = String(text).trim()

  const jsonStart = message.indexOf('{"error"')
  if (jsonStart >= 0) {
    try {
      const parsed = JSON.parse(message.slice(jsonStart))
      const serviceMessage = parsed?.error?.message || parsed?.message || ''
      if (serviceMessage) message = serviceMessage
    } catch {
      if (jsonStart > 0) message = message.slice(0, jsonStart).trim()
    }
  }

  const detailIndex = message.indexOf('详情见')
  if (detailIndex > 0) {
    message = message.slice(0, detailIndex).trim()
  }

  if (message.includes('上游已确认视频生成失败')) {
    return '视频生成失败，请更换提示词、模型或稍后重试'
  }
  if (message.includes('dmxapi_task_failed') || message.includes('任务失败') || message.includes('status=FAILED')) {
    return '视频任务失败，请调整提示词、参数或稍后重试'
  }
  if (message.includes('轮询连续失败')) {
    if (message.includes('无可用渠道')) return '当前模型暂不可用，请联系管理员处理'
    return '视频任务轮询失败，请稍后重试'
  }
  if (message.includes('任务轮询超时')) {
    return '视频任务处理超时，请稍后重试'
  }
  if (message.includes('HTTP 400')) {
    return '请求参数校验失败，请检查后重试'
  }
  if (message.includes('HTTP 403')) {
    return '生成服务访问受限，请联系管理员处理'
  }
  if (message.includes('HTTP 429')) {
    return '生成服务繁忙，请稍后重试'
  }
  if (message.includes('HTTP 500') || message.includes('HTTP 502') || message.includes('HTTP 503')) {
    return '生成服务暂时异常，请稍后重试'
  }

  if (message.includes('上游')) {
    return message.replace(/上游/g, '生成服务')
  }
  return message
}

function summarizeTaskError(row) {
  return simplifyErrorText(row?.error_message || row?.last_poll_error || '任务失败')
}

function isRecoverableVideoDiagnostic(row) {
  if (!row || row.task_type !== 'video') return false
  if (!['pending', 'running'].includes(row.status)) return false
  const text = String(row.result_diagnostic || row.last_poll_error || '')
  return Boolean(text)
}

function summarizeDiagnostic(row) {
  const text = String(row?.result_diagnostic || '')
  if (text.includes('后台处理暂未开始') || text.includes('后台处理可能中断') || /worker/i.test(text)) {
    return text
  }
  if (isRecoverableVideoDiagnostic(row)) {
    const retryCount = Number(row?.poll_failures || 0)
    return retryCount > 0
      ? `轮询出现短暂异常，系统正在自动重试（已重试 ${retryCount} 次）`
      : '轮询出现短暂异常，系统正在自动重试'
  }
  return simplifyErrorText(text)
}

function settledTaskNoticeText(row) {
  if (row?.status === 'success') {
    return '任务已完成，查看后会进入历史记录。'
  }
  if (row?.status === 'cancelled') {
    return '任务已取消，查看后会进入历史记录。'
  }
  return summarizeTaskError(row)
}

function resolveTaskResultUrl(url) {
  if (!url) return ''
  if (/^https?:\/\//i.test(url)) return url
  if (!url.startsWith('/')) return url

  const { protocol, hostname, port, origin } = window.location
  if (url.startsWith('/videos/')) {
    if (port === '3000') return `${protocol}//${hostname}:8100${url}`
    return resolveDeploymentUrl(url)
  }
  return `${origin}${url}`
}

function normalizeTask(row) {
  const resolvedResultUrl = resolveTaskResultUrl(row.result_url)
  const originalVideoUrl = row.result_data?.original_url || ''
  const resolvedOriginalVideoUrl = resolveTaskResultUrl(originalVideoUrl)
  const videoResultLink = resolvedResultUrl || row.result_url || resolvedOriginalVideoUrl || originalVideoUrl || ''
  const isBrowserLocalStorage = Boolean(row.browser_local_storage || row.storage_policy === 'browser_local')
  const playgroundRunId = row.playground_run_id || row.result_data?.playground_run_id || ''
  return {
    ...row,
    isLocalVideo: !!row.is_local_video,
    isBrowserLocalStorage,
    playgroundRunId,
    browserLocalCacheKey: playgroundRunId ? `playground:video:${playgroundRunId}:primary` : '',
    browserLocalCached: false,
    localCacheSaving: false,
    localCacheError: '',
    storageStatus: row.storage_status || '',
    result_url: resolvedResultUrl || row.result_url,
    videoPreviewUrl: resolvedResultUrl || row.result_url,
    originalVideoUrl: resolvedOriginalVideoUrl || originalVideoUrl,
    videoResultLink,
    videoFileName: extractVideoFileName(videoResultLink),
  }
}

async function hydrateBrowserLocalVideoState(rows = []) {
  let autoCacheCount = 0
  for (const row of rows) {
    if (!row.isBrowserLocalStorage || !row.browserLocalCacheKey) continue
    try {
      const record = await getLocalArtifactBlob(row.browserLocalCacheKey)
      if (record?.blob) {
        const url = blobToObjectUrl(record)
        if (!url) continue
        localVideoObjectUrls.push(url)
        row.browserLocalCached = true
        row.storageStatus = '当前浏览器已保存'
        row.videoPreviewUrl = url
        row.videoResultLink = url
        row.videoFileName = extractVideoFileName(row.result_url || row.originalVideoUrl || 'video-result.mp4')
        void cleanupLegacyLocalArtifacts('video', row.playgroundRunId || row.id, [row.browserLocalCacheKey])
        void syncTaskVideoLocalArtifact(row, record.blob)
        continue
      }
    } catch (error) {
      console.warn('读取浏览器本地视频缓存失败', error)
    }

    if (shouldAutoCacheBrowserLocalVideo(row) && autoCacheCount < MAX_AUTO_BROWSER_CACHE_PER_LOAD) {
      autoCacheCount += 1
      autoCacheAttemptedKeys.add(row.browserLocalCacheKey)
      void cacheTaskVideoToBrowser(row, { silent: true, auto: true })
    }
  }
}

function shouldAutoCacheBrowserLocalVideo(row) {
  return Boolean(
    row?.isBrowserLocalStorage
    && row.status === 'success'
    && row.videoResultLink
    && row.browserLocalCacheKey
    && !row.browserLocalCached
    && !row.localCacheSaving
    && !autoCacheAttemptedKeys.has(row.browserLocalCacheKey)
    && !autoCacheInFlightKeys.has(row.browserLocalCacheKey)
  )
}

async function fetchTaskVideoBlob(row) {
  try {
    const directBlob = await fetchBlobSafely(row.videoResultLink)
    if (directBlob) return directBlob
  } catch (error) {
    console.warn('直接读取视频外链失败，改用后端临时代理', error)
  }

  const proxiedBlob = await downloadBrowserLocalTaskVideo(row.id)
  if (proxiedBlob instanceof Blob) return proxiedBlob
  throw new Error('视频保存失败，请直接下载视频')
}

async function cleanupLegacyLocalArtifacts(type, runId, keepKeys = []) {
  if (!type || !runId) return
  const keep = new Set((keepKeys || []).filter(Boolean))
  try {
    const records = await listLocalArtifactsByRun(runId, type)
    await Promise.all(
      records
        .filter(record => record?.key && !keep.has(record.key))
        .map(record => deleteLocalArtifactBlob(record.key))
    )
  } catch (error) {
    console.warn('清理旧本地视频缓存失败', error)
  }
}

async function syncTaskVideoLocalArtifact(row, blob) {
  if (!row?.playgroundRunId || !(blob instanceof Blob)) return
  try {
    await createPlaygroundArtifact(row.playgroundRunId, {
      type: 'video',
      storage_backend: 'browser_indexeddb',
      local_key: row.browserLocalCacheKey,
      url: row.result_url || row.originalVideoUrl || row.videoResultLink || '',
      mime_type: blob.type || 'video/mp4',
      size_bytes: blob.size || 0,
      metadata_json: {
        task_id: row.id,
        playground_run_id: row.playgroundRunId,
        model: row.model_name,
        result_data: row.result_data || {},
      },
    })
  } catch (error) {
    console.warn('同步测试广场本地视频索引失败', error)
  }
}

async function cacheTaskVideoToBrowser(row, options = {}) {
  if (!row?.isBrowserLocalStorage || !row.videoResultLink || !row.browserLocalCacheKey) return
  const { silent = false, auto = false } = options
  autoCacheInFlightKeys.add(row.browserLocalCacheKey)
  row.localCacheSaving = true
  row.localCacheError = ''
  try {
    const blob = await fetchTaskVideoBlob(row)
    if (!blob) throw new Error('当前视频链接无法写入浏览器缓存')
    const record = await putLocalArtifactBlob({
      key: row.browserLocalCacheKey,
      blob,
      type: 'video',
      sessionId: 'task-center',
      runId: row.playgroundRunId || row.id,
      metadata: {
        task_id: row.id,
        playground_run_id: row.playgroundRunId,
        model: row.model_name,
      },
    })
    await cleanupLegacyLocalArtifacts('video', row.playgroundRunId || row.id, [row.browserLocalCacheKey])
    await syncTaskVideoLocalArtifact(row, blob)
    const url = blobToObjectUrl(record)
    if (url) {
      localVideoObjectUrls.push(url)
      row.videoPreviewUrl = url
      row.videoResultLink = url
    }
    row.browserLocalCached = true
    row.storageStatus = '当前浏览器已保存'
    if (!silent) ElMessage.success('视频已保存到当前浏览器')
  } catch (error) {
    const message = '浏览器直连受跨域限制，临时代理保存也未完成；请直接下载视频'
    row.localCacheError = message
    if (!silent) ElMessage.warning(message)
    if (auto) console.warn('自动保存视频到本地浏览器失败', error)
  } finally {
    autoCacheInFlightKeys.delete(row.browserLocalCacheKey)
    row.localCacheSaving = false
  }
}

function extractVideoFileName(url) {
  if (!url) return ''
  try {
    const parsed = new URL(url, window.location.origin)
    const pathname = parsed.pathname || ''
    const fileName = pathname.split('/').filter(Boolean).pop()
    return fileName || 'video-result.mp4'
  } catch {
    return 'video-result.mp4'
  }
}

function extractImageFileName(url) {
  if (!url) return 'image-result.png'
  try {
    const parsed = new URL(url, window.location.origin)
    const pathname = parsed.pathname || ''
    const fileName = pathname.split('/').filter(Boolean).pop()
    return fileName || 'image-result.png'
  } catch {
    return 'image-result.png'
  }
}

function isPreviewableImageTask(row) {
  return Boolean(row && (['image', 'image_edit', 'midjourney'].includes(row.task_type) || row.mj_image_url))
}

function isPreviewableVideoTask(row) {
  return row?.task_type === 'video'
}

function getTaskErrorDetail(row) {
  return String(row?.error_message || row?.last_poll_error || row?.result_diagnostic || '').trim()
}

function hasTaskErrorPreview(row) {
  return Boolean(row && ['failed', 'cancelled'].includes(row.status))
}

function getTaskResultLink(row) {
  if (!row) return ''
  if (isPreviewableVideoTask(row)) {
    return row.videoResultLink || resolveTaskResultUrl(row.result_url) || row.result_url || ''
  }
  return resolveTaskResultUrl(row.mj_image_url || row.result_url) || row.mj_image_url || row.result_url || ''
}

function canPreviewTaskResult(row) {
  if (hasTaskErrorPreview(row)) return true
  return Boolean(
    row?.status === 'success'
    && getTaskResultLink(row)
    && (isPreviewableVideoTask(row) || isPreviewableImageTask(row))
  )
}

function emptyPreviewMedia() {
  return {
    kind: '',
    title: '',
    url: '',
    link: '',
    fileName: 'result',
    error: '',
    detail: '',
    status: '',
    channel: '',
    createdAt: '',
  }
}

function previewMediaTask(row) {
  if (hasTaskErrorPreview(row)) {
    const detail = getTaskErrorDetail(row)
    previewMedia.value = {
      ...emptyPreviewMedia(),
      kind: 'error',
      title: row.model_name || row.action || '任务失败',
      error: summarizeTaskError(row),
      detail,
      status: statusLabel(row.status),
      channel: userStore.isSuperAdmin ? (row.actual_channel_name || '') : '',
      createdAt: formatTime(row.created_at),
    }
    previewDialogVisible.value = true
    return
  }
  const link = getTaskResultLink(row)
  if (!link) return
  const kind = isPreviewableImageTask(row) ? 'image' : 'video'
  const title = row.model_name || row.action || (kind === 'image' ? '图片结果' : '视频结果')
  previewMedia.value = {
    kind,
    title,
    url: kind === 'video' ? (row.videoPreviewUrl || link) : link,
    link,
    fileName: kind === 'image' ? extractImageFileName(link) : (row.videoFileName || extractVideoFileName(link)),
    error: '',
  }
  previewDialogVisible.value = true
}

function handlePreviewMediaError() {
  const current = previewMedia.value
  if (current.kind === 'video' && current.url && current.link && current.url !== current.link) {
    previewMedia.value = { ...current, url: current.link, error: '' }
    return
  }
  const label = current.kind === 'image' ? '图片' : '视频'
  previewMedia.value = {
    ...current,
    url: '',
    error: `${label}预览暂时无法加载，可点击新窗口打开或下载${label}`,
  }
}

function resetPreviewMedia() {
  previewMedia.value = emptyPreviewMedia()
}

const dismissSettledTask = async (taskId) => {
  if (!taskId) return
  dismissedSettledTaskIds.add(taskId)
  activeTasks.value = activeTasks.value.filter(row => row.id !== taskId)
  await loadTasks()
  syncBalanceSoon()
}

function buildBalanceSyncSignature(rows) {
  return rows
    .filter(row => row.task_type === 'video')
    .map(row => [
      row.id,
      row.status || '',
      row.refunded_at || '',
      Number(row.refund_amount || 0).toFixed(4),
      Number(row.charge || 0).toFixed(4),
    ].join(':'))
    .join('|')
}

function syncBalanceSoon() {
  const delays = [0, 1200, 3000, 6000]
  for (const delay of delays) {
    const timer = setTimeout(() => {
      void userStore.refreshBalance(true)
    }, delay)
    balanceSyncTimers.push(timer)
  }
}

function maybeSyncBalanceForRows(rows = []) {
  const nextSignature = buildBalanceSyncSignature(rows)
  if (nextSignature && nextSignature !== balanceSyncSignature.value) {
    balanceSyncSignature.value = nextSignature
    syncBalanceSoon()
  }
}

const loadTasks = async () => {
  loading.value = true
  loadError.value = ''
  try {
    const params = { limit: pageSize, offset: (page.value - 1) * pageSize }
    if (taskType.value) params.task_type = taskType.value
    if (taskStatus.value) params.status = taskStatus.value
    const res = await getAdminTasks(params)
    tasks.value = await prepareTaskRows(res?.tasks || [])
    total.value = Number(res?.total) || 0
    maybeSyncBalanceForRows(tasks.value)
    if (page.value > 1 && !tasks.value.length && total.value > 0) {
      page.value -= 1
      return await loadTasks()
    }
    return true
  } catch (e) {
    const status = e.response?.status
    loadError.value =
      e.response?.data?.detail
      || (status === 403 ? '当前账号无权查看任务列表' : '')
      || e.message
      || '任务加载失败'
    total.value = 0
    return false
  } finally {
    loading.value = false
  }
}

const fetchActiveTaskRows = async () => {
  const baseParams = { limit: ACTIVE_TASK_POLL_LIMIT, offset: 0 }
  if (taskType.value) baseParams.task_type = taskType.value
  const responses = await Promise.all(
    Array.from(activeTaskStatuses).map(status => getAdminTasks({ ...baseParams, status }))
  )
  return prepareTaskRows(responses.flatMap(res => res?.tasks || []))
}

const fetchSettledTaskRowsByIds = async (ids = []) => {
  const uniqueIds = Array.from(new Set(ids.filter(Boolean)))
  if (!uniqueIds.length) return []
  const rows = await Promise.all(
    uniqueIds.map(async id => {
      try {
        return await getAdminTask(id)
      } catch (error) {
        console.warn('读取任务最终状态失败', error)
        return null
      }
    })
  )
  return prepareTaskRows(
    rows
      .filter(Boolean)
      .filter(row => taskMatchesTypeFilter(row))
      .filter(row => isSettledTask(row))
      .filter(row => !dismissedSettledTaskIds.has(row.id))
  )
}

const loadActiveTasks = async ({ detectSettled = true } = {}) => {
  const requestSeq = ++activeTaskRequestSeq
  const previousRunningIds = runningTasks.value.map(row => row.id).filter(Boolean)

  try {
    const nextRunning = await fetchActiveTaskRows()
    const nextRunningIds = new Set(nextRunning.map(row => row.id))
    let nextSettled = settledTaskNotices.value
      .filter(row => taskMatchesTypeFilter(row))
      .filter(row => !dismissedSettledTaskIds.has(row.id))

    if (detectSettled && previousRunningIds.length) {
      const missingIds = previousRunningIds.filter(id => !nextRunningIds.has(id) && !dismissedSettledTaskIds.has(id))
      if (missingIds.length) {
        const settledRows = await fetchSettledTaskRowsByIds(missingIds)
        if (settledRows.length) {
          nextSettled = mergeTaskRows([...settledRows, ...nextSettled])
          maybeSyncBalanceForRows([...tasks.value, ...settledRows])
        }
      }
    }

    if (requestSeq !== activeTaskRequestSeq) return true
    activeTasks.value = mergeTaskRows([...nextRunning, ...nextSettled])

    if (runningTasks.value.length) {
      startPolling()
    } else {
      stopPolling()
    }
    return true
  } catch (error) {
    console.warn('刷新进行中任务失败', error)
    return false
  }
}

const pollActiveTasks = async () => {
  await loadActiveTasks({ detectSettled: true })
}

const refreshTaskLists = async (options = {}) => {
  const { manual = false } = options
  if (manual && refreshing.value) return

  refreshing.value = true
  try {
    const [historyOk, activeOk] = await Promise.all([
      loadTasks(),
      loadActiveTasks({ detectSettled: false }),
    ])
    if (runningTasks.value.length) startPolling()
    if (manual) {
      if (historyOk && activeOk) {
        ElMessage.success('已刷新')
      } else {
        ElMessage.warning(loadError.value || '刷新完成，部分任务状态暂未更新')
      }
    }
  } catch (error) {
    console.warn('刷新任务列表失败', error)
    if (manual) ElMessage.error('刷新失败，请稍后重试')
  } finally {
    refreshing.value = false
  }
}

const reviewSettledTask = async (task) => {
  if (!task?.id) return
  if (canPreviewTaskResult(task)) {
    previewReviewedTaskId.value = task.id
    previewMediaTask(task)
    return
  }
  await dismissSettledTask(task.id)
}

const handlePreviewDialogClosed = async () => {
  resetPreviewMedia()
  const taskId = previewReviewedTaskId.value
  previewReviewedTaskId.value = ''
  if (taskId) {
    await dismissSettledTask(taskId)
  }
}

const deleteTask = async (task) => {
  try {
    await ElMessageBox.confirm(`确认删除任务 ${task.id}？`, '删除任务', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await deleteAdminTask(task.id)
    ElMessage.success('已删除')
    await loadTasks()
    syncBalanceSoon()
  } catch (e) {}
}

const handlePageChange = async (nextPage) => {
  page.value = nextPage
  await loadTasks()
}

const handleFilterChange = async () => {
  page.value = 1
  await refreshTaskLists()
}

// 检查是否有进行中的任务
const hasActiveTasks = () => {
  return runningTasks.value.length > 0
}

// 启动轮询
const startPolling = () => {
  if (pollInterval.value) return
  pollInterval.value = setInterval(() => {
    if (hasActiveTasks()) {
      pollActiveTasks()
    } else {
      stopPolling()
    }
  }, 5000) // 每5秒轮询一次
}

// 停止轮询
const stopPolling = () => {
  if (pollInterval.value) {
    clearInterval(pollInterval.value)
    pollInterval.value = null
  }
}

onMounted(() => {
  void compactLocalVideoArtifacts().catch(error => console.warn('清理重复本地视频缓存失败', error))
  void refreshTaskLists()
})

onUnmounted(() => {
  stopPolling()
  while (localVideoObjectUrls.length) {
    URL.revokeObjectURL(localVideoObjectUrls.pop())
  }
  while (balanceSyncTimers.length) {
    clearTimeout(balanceSyncTimers.pop())
  }
})
</script>

<style scoped>
.dark-page { min-height: 100%; }
.page-title { font-family: var(--font-sans); font-size: 24px; font-weight: 800; letter-spacing: 0; color: var(--color-text-primary); }
.page-desc { font-size: 13px; color: var(--color-text-muted); margin-top: 2px; }
.task-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.running-task-section {
  margin-bottom: 16px;
}
.section-title-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.section-title {
  margin: 0;
  font-size: 16px;
  font-weight: 800;
  color: var(--color-text-primary);
  letter-spacing: 0;
}
.running-card-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.task-card-fade-enter-active,
.task-card-fade-leave-active,
.task-card-fade-move {
  transition: opacity .18s ease, transform .18s ease;
}
.task-card-fade-enter-from,
.task-card-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
.running-task-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 126px;
  padding: 16px;
  background: #fff;
  border: 1px solid rgba(124,58,237,0.22);
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.04);
}
.running-task-card:hover {
  border-color: rgba(124,58,237,0.34);
  box-shadow: 0 8px 22px rgba(124,58,237,0.08);
}
.running-task-card.is-settled {
  border-color: rgba(16,185,129,0.28);
  background: linear-gradient(180deg, #fff 0%, rgba(16,185,129,0.03) 100%);
}
.running-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.running-title-group {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.running-model {
  display: block;
  max-width: 100%;
  padding: 0;
  background: transparent;
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.35;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.running-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.compact-badge {
  padding: 2px 8px;
}
.task-chip {
  display: inline-flex;
  align-items: center;
  max-width: 150px;
  height: 22px;
  padding: 0 8px;
  border-radius: 5px;
  color: var(--color-text-muted);
  background: var(--color-bg-page);
  border: 1px solid var(--color-border-light);
  font-size: 11px;
  font-family: var(--font-mono);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.running-card-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
}
.running-card-meta span {
  min-width: 0;
}
.running-card-meta span + span::before {
  content: '';
  display: inline-block;
  width: 3px;
  height: 3px;
  margin: 0 8px 2px 0;
  border-radius: 999px;
  background: var(--color-border-hover);
}
.running-diagnostic,
.running-warning {
  margin-top: -2px;
  padding: 8px 10px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.55;
}
.running-diagnostic {
  color: var(--color-text-muted);
  background: var(--color-bg-page);
}
.running-warning {
  color: var(--color-warning);
  background: rgba(245,158,11,0.08);
}
.running-card-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: auto;
}

.tech-card { background: #fff; border: 1px solid var(--color-border); border-radius: 8px; overflow: hidden; }
.tech-card .card-body { padding: 0; }
.history-card {
  border-radius: 0;
}
.history-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 18px;
  border-bottom: 1px solid var(--color-border-light);
}
.table-card { overflow-x: auto; }
.history-card .table-card {
  border-radius: 0;
}
.history-card .data-table {
  table-layout: fixed;
  border-radius: 0;
}
.task-table-centered th,
.task-table-centered td {
  text-align: center;
  vertical-align: middle;
}
.task-table-centered .right {
  text-align: center;
}
.task-table-centered .owner-cell {
  align-items: center;
  text-align: center;
}
.table-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px 18px;
  border-top: 1px solid var(--color-border);
  background: #fff;
}

.task-table-basic .col-model { width: 28%; }
.task-table-basic .col-type { width: 13%; }
.task-table-basic .col-status { width: 13%; }
.task-table-basic .col-time { width: 22%; }
.task-table-basic .col-result { width: 12%; }
.task-table-basic .col-actions { width: 12%; }
.task-table-admin .col-model { width: 22%; }
.task-table-admin .col-owner { width: 18%; }
.task-table-admin .col-type { width: 12%; }
.task-table-admin .col-status { width: 12%; }
.task-table-admin .col-time { width: 18%; }
.task-table-admin .col-result { width: 9%; }
.task-table-admin .col-actions { width: 9%; }
.task-table-super-admin .col-owner { width: 14%; }
.task-table-super-admin .col-model { width: 18%; }
.task-table-super-admin .col-channel { width: 14%; }
.task-table-super-admin .col-type { width: 9%; }
.task-table-super-admin .col-status { width: 9%; }
.task-table-super-admin .col-time { width: 16%; }
.task-table-super-admin .col-result { width: 9%; }
.task-table-super-admin .col-actions { width: 11%; }

.tech-badge {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 10px; border-radius: 6px;
  font-size: 11.5px; font-weight: 500;
  font-family: var(--font-mono); letter-spacing: 0.01em;
}
.badge-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.badge-green { color: var(--color-success); background: rgba(16,185,129,0.08); }
.badge-green .badge-dot { background: var(--color-success); }
.badge-amber { color: var(--color-warning); background: rgba(245,158,11,0.08); }
.badge-amber .badge-dot { background: var(--color-warning); }
.badge-rose { color: var(--color-danger); background: rgba(244,63,94,0.08); }
.badge-rose .badge-dot { background: var(--color-danger); }
.badge-blue { color: var(--color-primary); background: rgba(59,130,246,0.08); }
.badge-blue .badge-dot { background: var(--color-primary); }
.badge-purple { color: #7c3aed; background: rgba(124,58,237,0.08); }
.task-skeleton {
  display: grid;
  grid-template-columns: 1.7fr 1fr 1fr 1.4fr 0.8fr 0.8fr;
  gap: 12px;
  align-items: center;
  min-height: 52px;
}
.task-skeleton.is-admin {
  grid-template-columns: 1.4fr 1.15fr 0.85fr 0.85fr 1.15fr 0.75fr 0.7fr;
}
.task-skeleton.is-super-admin {
  grid-template-columns: 1.25fr 1.15fr 1.1fr 0.8fr 0.8fr 1.1fr 0.75fr 0.65fr;
}
.task-skeleton-chip,
.task-skeleton-bar {
  display: block;
  height: 14px;
  border-radius: 999px;
  background: linear-gradient(90deg, rgba(148,163,184,0.12) 0%, rgba(148,163,184,0.28) 45%, rgba(148,163,184,0.12) 100%);
  background-size: 200% 100%;
  animation: task-skeleton-shimmer 1.2s linear infinite;
}
.task-skeleton-bar { height: 8px; }
.w-8 { width: 48px; }
.w-10 { width: 72px; }
.w-12 { width: 88px; }
.w-14 { width: 104px; }
.w-16 { width: 120px; }
.w-18 { width: 140px; }
.w-28 { width: 180px; }
@keyframes task-skeleton-shimmer {
  from { background-position: 200% 0; }
  to { background-position: -200% 0; }
}
.badge-purple .badge-dot { background: #7c3aed; }
.badge-muted { color: var(--color-text-muted); background: var(--color-bg-secondary); }
.badge-muted .badge-dot { background: var(--color-text-muted); }

.cell-code { font-size: 11px; font-family: var(--font-mono); background: var(--color-bg-secondary); padding: 2px 8px; border-radius: 5px; color: var(--color-text-primary); }
.owner-cell { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.owner-name,
.owner-meta {
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.owner-name { font-size: 12px; }
.owner-meta { font-size: 11px; color: var(--color-text-muted); }
.cell-mono { font-size: 12px; font-family: var(--font-mono); }
.cell-muted { font-size: 12px; color: var(--color-text-muted); }
.cell-time { font-size: 12px; color: var(--color-text-muted); font-family: var(--font-mono); }
.cell-link { font-size: 12px; color: var(--color-primary); text-decoration: none; }
.cell-link:hover { text-decoration: underline; }
.cell-link-button {
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--color-primary);
  font-size: 12px;
  cursor: pointer;
  font-family: var(--font-sans);
}
.cell-link-button:hover { text-decoration: underline; }
.cell-link-button:disabled {
  color: var(--color-text-muted);
  cursor: not-allowed;
  text-decoration: none;
}
.cell-error { font-size: 11px; color: var(--color-danger); }
.cell-warning { font-size: 11px; color: var(--color-warning); margin-bottom: 4px; line-height: 1.5; }
.cell-debug { font-size: 10px; color: var(--color-text-muted); margin-top: 4px; line-height: 1.5; }
.result-header,
.actions-header,
.result-cell,
.actions-cell {
  text-align: center;
}
.result-cell {
  min-width: 88px;
  text-align: center;
}
.media-result-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  flex-wrap: wrap;
  min-height: 28px;
}
.preview-media-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.preview-media-title {
  color: var(--color-text-secondary);
  font-size: 13px;
  font-family: var(--font-mono);
}
.dialog-error-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 14px;
  border: 1px solid rgba(244,63,94,0.18);
  border-radius: 8px;
  background: rgba(244,63,94,0.04);
}
.dialog-error-summary {
  color: var(--color-danger);
  font-size: 13px;
  line-height: 1.7;
}
.dialog-error-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  color: var(--color-text-muted);
  font-size: 12px;
}
.dialog-error-detail {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.dialog-error-label {
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
}
.dialog-error-detail pre {
  max-height: 260px;
  overflow: auto;
  margin: 0;
  padding: 12px;
  border-radius: 7px;
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--font-mono);
}
.dialog-image {
  width: 100%;
  max-height: 68vh;
  object-fit: contain;
  border-radius: 8px;
  background: var(--color-bg-secondary);
}
.dialog-video {
  width: 100%;
  max-height: 68vh;
  border-radius: 8px;
  background: #000;
}
:deep(.media-preview-dialog .el-dialog__footer) {
  text-align: left;
}
.preview-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
}
.preview-footer-title {
  flex: 1 1 auto;
  min-width: 0;
  max-width: none;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: left;
}
.preview-footer-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 16px;
  flex-shrink: 0;
}
.action-group {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-width: 0;
}

.btn-ghost {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 0 12px; height: 30px; background: transparent;
  color: var(--color-text-muted); font-size: 12.5px; font-weight: 500;
  border: 1px solid var(--color-border); border-radius: 6px; cursor: pointer;
  font-family: var(--font-sans);
  white-space: nowrap;
  flex-shrink: 0;
}
.btn-ghost:hover { border-color: var(--color-border); color: var(--color-text-primary); background: var(--color-bg-hover); }
.btn-ghost:disabled {
  cursor: not-allowed;
  opacity: 0.58;
  color: var(--color-text-muted);
  background: var(--color-bg-secondary);
}
.btn-ghost:disabled:hover {
  border-color: var(--color-border);
  color: var(--color-text-muted);
  background: var(--color-bg-secondary);
}
.refresh-button {
  min-width: 72px;
  justify-content: center;
}
@media (max-width: 1100px) {
  .running-card-grid { grid-template-columns: 1fr; }
}

@media (max-width: 720px) {
  .task-toolbar { justify-content: flex-start; }
  .running-task-card { padding: 14px; }
  .running-card-head { flex-direction: column; align-items: flex-start; }
}
</style>
