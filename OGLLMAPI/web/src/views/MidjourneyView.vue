<template>
  <div>
    <div class="page-header"><h2>Midjourney 创作</h2></div>

    <!-- 创作输入 -->
    <div class="content-card" style="margin-bottom:12px">
      <div class="card-body-pad">
        <div class="prompt-row">
          <el-input v-model="prompt" placeholder="描述你想要的图片，例如: a cute cat in space, cyberpunk style --ar 16:9" class="prompt-input" />
          <button class="generate-btn" @click="submitImagine" :disabled="submitting || !prompt.trim()">
            {{ submitting ? '提交中...' : '生成图片' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 任务列表 -->
    <div class="content-card">
      <div class="card-header">
        <h3>我的作品</h3>
        <el-button size="small" @click="loadTasks">刷新</el-button>
      </div>
      <div class="card-body-pad">
        <div v-if="loading && !tasks.length" class="grid-3" aria-busy="true" aria-label="正在加载作品">
          <div v-for="item in 6" :key="item" class="task-card">
            <el-skeleton :rows="4" animated />
          </div>
        </div>
        <div v-else-if="tasks.length" class="grid-3">
          <div v-for="task in tasks" :key="task.id" class="task-card">
            <!-- 图片预览 -->
            <div class="task-preview">
              <el-image v-if="task.mj_image_url || task.result_url" :src="task.mj_image_url || task.result_url"
                fit="cover" style="width:100%;height:100%" :preview-src-list="[task.mj_image_url || task.result_url]" />
              <template v-else>
                <div class="task-placeholder">
                  <el-icon size="28"><Loading v-if="task.status === 'running' || task.status === 'pending'" /><WarningFilled v-else-if="task.status === 'failed'" /><Picture v-else /></el-icon>
                  <div class="task-status-text">{{ statusLabel(task.status) }}</div>
                </div>
              </template>
            </div>
            <!-- 信息 -->
            <div class="task-info">
              <div class="task-meta">{{ task.action }} · {{ task.created_at?.replace('T',' ').slice(0,16) }}</div>
              <el-progress v-if="task.status === 'running'" :percentage="task.progress" :stroke-width="4" style="margin:6px 0" />
              <div v-if="task.error_message" class="task-error">{{ task.error_message }}</div>
              <!-- 操作按钮 -->
              <div v-if="task.status === 'success' && (task.mj_image_url || task.result_url)" class="task-actions">
                <button v-for="i in 4" :key="'U'+i" class="action-btn" @click="doAction(task, 'upscale', i)">U{{ i }}</button>
                <button v-for="i in 4" :key="'V'+i" class="action-btn" @click="doAction(task, 'variation', i)">V{{ i }}</button>
                <button class="action-btn reroll" @click="doAction(task, 'reroll')">Reroll</button>
              </div>
            </div>
          </div>
        </div>
        <div v-else class="empty-state" style="padding:48px 0">
          <div class="empty-text">还没有作品，输入提示词开始创作</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Loading, WarningFilled, Picture } from '@element-plus/icons-vue'
import { mjImagine, mjAction, getMjTasks } from '../api/index.js'

const prompt = ref('')
const submitting = ref(false)
const loading = ref(false)
const tasks = ref([])
let pollTimer = null

const statusLabel = s => ({ success: '已完成', failed: '失败', cancelled: '已取消', running: '生成中...', pending: '排队中' }[s] || s)

const loadTasks = async () => {
  loading.value = true
  try {
    const res = await getMjTasks()
    tasks.value = res?.tasks || []
  } catch (e) { tasks.value = [] }
  loading.value = false
}

const submitImagine = async () => {
  submitting.value = true
  try {
    await mjImagine({ prompt: prompt.value.trim() })
    ElMessage.success('已提交')
    prompt.value = ''
    loadTasks()
  } catch (e) {}
  submitting.value = false
}

const doAction = async (task, action, index) => {
  try {
    await mjAction({ task_id: task.id, action, index })
    ElMessage.success('操作已提交')
    loadTasks()
  } catch (e) {}
}

// 轮询进行中的任务
const startPolling = () => {
  pollTimer = setInterval(() => {
    const hasRunning = tasks.value.some(t => t.status === 'running' || t.status === 'pending')
    if (hasRunning) loadTasks()
  }, 5000)
}

onMounted(() => { loadTasks(); startPolling() })
onUnmounted(() => { if (pollTimer) clearInterval(pollTimer) })
</script>

<style scoped>
.prompt-row {
  display: flex;
  gap: 12px;
  align-items: center;
}
.prompt-input {
  flex: 1;
}
.prompt-input :deep(.el-input__wrapper) {
  background: #0c0e12;
  box-shadow: 0 0 0 1px rgba(255,255,255,0.06) inset;
  border-radius: 10px;
}
.prompt-input :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px rgba(255,255,255,0.12) inset;
}
.prompt-input :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px rgba(0,212,255,0.4) inset;
}
.prompt-input :deep(.el-input__inner) {
  color: #e8eaed;
}
.prompt-input :deep(.el-input__inner::placeholder) {
  color: #4a5568;
}

.generate-btn {
  height: 36px;
  padding: 0 20px;
  border: none;
  border-radius: 8px;
  background: linear-gradient(135deg, #00d4ff, #3b82f6);
  color: #000;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.25s;
  font-family: 'Outfit', sans-serif;
}
.generate-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 6px 20px rgba(0,212,255,0.25);
}
.generate-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.task-card {
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 14px;
  overflow: hidden;
  transition: all 0.3s cubic-bezier(0.16,1,0.3,1);
  background: #10131a;
}
.task-card:hover {
  border-color: rgba(255,255,255,0.12);
  transform: translateY(-2px);
  box-shadow: 0 12px 40px rgba(0,0,0,0.3);
}
.task-preview {
  height: 200px;
  background: #0c0e12;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.task-placeholder {
  text-align: center;
  color: #4a5568;
}
.task-status-text {
  margin-top: 6px;
  font-size: 11px;
}
.task-info {
  padding: 12px 14px;
}
.task-meta {
  font-size: 11px;
  color: #4a5568;
  margin-bottom: 4px;
  font-family: 'JetBrains Mono', monospace;
}
.task-error {
  font-size: 11px;
  color: #f43f5e;
  margin-top: 4px;
}
.task-actions {
  margin-top: 8px;
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}
.action-btn {
  height: 26px;
  padding: 0 10px;
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 6px;
  background: transparent;
  color: #8b9ab5;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  font-family: 'JetBrains Mono', monospace;
}
.action-btn:hover {
  border-color: rgba(0,212,255,0.3);
  color: #00d4ff;
  background: rgba(0,212,255,0.05);
}
.action-btn.reroll {
  border-color: rgba(139,92,246,0.2);
}
.action-btn.reroll:hover {
  border-color: rgba(139,92,246,0.4);
  color: #8b5cf6;
  background: rgba(139,92,246,0.05);
}

.empty-state {
  text-align: center;
}
.empty-text {
  color: #4a5568;
  font-size: 14px;
}

:deep(.el-progress-bar__outer) {
  background-color: rgba(255,255,255,0.06);
}
:deep(.el-progress-bar__inner) {
  background: linear-gradient(90deg, #00d4ff, #3b82f6);
}
</style>
