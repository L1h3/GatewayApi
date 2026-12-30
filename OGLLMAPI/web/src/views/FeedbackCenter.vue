<template>
  <div class="dark-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">帮助与反馈</h2>
        <p class="page-desc">快速找到接入、计费、调用失败和任务相关问题的解决方法</p>
      </div>
    </div>

    <section class="help-hero">
      <div class="faq-categories" role="tablist" aria-label="问题分类">
        <button
          v-for="category in faqCategoryOptions"
          :key="category.value"
          class="faq-category-btn"
          :class="{ active: faqCategory === category.value }"
          type="button"
          @click="setFaqCategory(category.value)"
        >
          {{ category.label }}
        </button>
      </div>
    </section>

    <section class="faq-panel">
      <div class="faq-panel-header">
        <div>
          <h3>常见问题</h3>
        </div>
      </div>
      <div v-if="filteredFaqItems.length" class="faq-list">
        <article v-for="item in filteredFaqItems" :key="item.id" class="faq-item" :class="{ open: isFaqOpen(item.id) }">
          <button class="faq-question" type="button" @click="toggleFaq(item.id)">
            <span>{{ item.question }}</span>
            <span class="faq-chevron">{{ isFaqOpen(item.id) ? '-' : '+' }}</span>
          </button>
          <div v-if="isFaqOpen(item.id)" class="faq-answer">
            <p v-for="line in item.answer" :key="line">{{ line }}</p>
            <div v-if="item.links?.length" class="faq-links">
              <button v-for="link in item.links" :key="link.to" class="faq-link-btn" type="button" @click="goPath(link.to)">
                {{ link.label }}
              </button>
            </div>
          </div>
        </article>
      </div>
      <div v-else class="faq-empty">
        <p>没有找到相关问题，可以提交反馈让我们帮你定位。</p>
        <button v-if="canCreateFeedback" class="btn btn-accent" type="button" @click="showCreate">意见反馈</button>
      </div>
    </section>

    <section v-if="showAdminWorkbench" class="admin-workbench">
      <div class="admin-workbench-header">
        <div>
          <h3>反馈处理</h3>
          <p>{{ pageDesc }}</p>
        </div>
        <div class="admin-workbench-controls">
          <div class="view-switch">
            <button class="view-switch-btn" :class="{ active: activeView === 'feedback' }" @click="switchView('feedback')">反馈记录</button>
            <button class="view-switch-btn" :class="{ active: activeView === 'notice' }" @click="switchView('notice')">系统通知</button>
          </div>
          <div class="toolbar-filters">
            <DarkSelect v-model="currentStatus" :options="currentStatusOptions" style="width:124px" :filterable="false" @change="load" />
          </div>
          <div v-if="canSendSystemNotice" class="toolbar-actions">
            <button class="btn btn-ghost" @click="showNoticeCreate">
              <span class="btn-icon">✦</span>
              <span>发送通知</span>
            </button>
          </div>
        </div>
      </div>

    <div v-if="showAdminWorkbench && activeView === 'feedback' && feedbackAttentionRows.length" class="feedback-activity-banner">
      <div class="feedback-activity-main">
        <div class="feedback-activity-title">
          <span class="feedback-activity-dot"></span>
          <span>{{ feedbackAttentionTitle }}</span>
        </div>
        <div class="feedback-activity-text">{{ feedbackAttentionText }}</div>
      </div>
      <div class="feedback-activity-actions">
        <button class="btn btn-accent" @click="focusLatestFeedback">查看最新</button>
      </div>
    </div>

    <div v-if="activeView === 'feedback' && feedbackAttentionRows.length" class="feedback-activity-banner">
      <div class="feedback-activity-main">
        <div class="feedback-activity-title">
          <span class="feedback-activity-dot"></span>
          <span>{{ feedbackAttentionTitle }}</span>
        </div>
        <div class="feedback-activity-text">{{ feedbackAttentionText }}</div>
      </div>
      <div class="feedback-activity-actions">
        <button class="btn btn-accent" @click="focusLatestFeedback">查看最新</button>
      </div>
    </div>

    <div class="table-card feedback-table-card">
      <div v-if="loading" class="loading-inline">
        <div class="loading-inline-track">
          <span class="loading-inline-bar"></span>
        </div>
        <span class="loading-inline-text">正在同步{{ activeView === 'feedback' ? '反馈记录' : '系统通知' }}</span>
      </div>
      <div v-if="loading" class="skeleton-list">
        <div class="skeleton-row" v-for="idx in 3" :key="idx">
          <span class="skeleton-block w-lg"></span>
          <span class="skeleton-block w-sm"></span>
          <span class="skeleton-block w-xs"></span>
          <span class="skeleton-block w-md"></span>
        </div>
      </div>
      <table v-if="activeView === 'feedback'" class="data-table" :class="{ 'is-loading': loading }">
        <thead>
          <tr>
            <th>{{ feedbackPrimaryColumnLabel }}</th>
            <th>{{ feedbackCounterpartColumnLabel }}</th>
            <th style="width:90px">优先级</th>
            <th style="width:90px">状态</th>
            <th style="width:170px">时间</th>
            <th style="width:170px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in items"
            :key="row.id"
            class="data-row clickable-row"
            :class="{ 'has-new-message': row.has_new_message }"
            @click="openDetail(row)"
          >
            <td>
              <div class="cell-name">
                <span>{{ row.subject }}</span>
                <span v-if="row.has_new_message" class="message-chip">新消息</span>
              </div>
              <div class="cell-sub">{{ row.last_message_preview || (row.is_sender ? '我发出' : '发给我') }}</div>
            </td>
            <td>
              <div class="cell-name">{{ counterpart(row).username }}</div>
              <div class="cell-sub">
                {{ roleLabel(counterpart(row).role) }}
                <template v-if="row.is_grouped"> · 已读 {{ row.read_count }}/{{ row.recipient_count }}</template>
              </div>
            </td>
            <td>
              <span class="priority-tag" :class="`prio-${row.priority}`">{{ priorityLabel(row.priority) }}</span>
            </td>
            <td>
              <span class="status-badge" :class="feedbackStatusClass(row)">
                <span class="dot"></span>{{ feedbackStatusLabel(row) }}
              </span>
            </td>
            <td>
              <div class="cell-sub mono">{{ formatTime(row.last_message_at || row.created_at) }}</div>
            </td>
            <td>
              <div style="display:flex; gap:6px; flex-wrap:wrap" @click.stop>
                <button class="btn-action" @click="openDetail(row)">详情</button>
                <button v-if="row.status !== 'closed'" class="btn-action danger" @click="handleClose(row)">关闭</button>
              </div>
            </td>
          </tr>
          <tr v-if="!items.length && !loading">
            <td colspan="6" class="table-empty">{{ feedbackEmptyText }}</td>
          </tr>
        </tbody>
      </table>

      <table v-else class="data-table" :class="{ 'is-loading': loading }">
        <thead>
          <tr>
            <th>{{ noticePrimaryColumnLabel }}</th>
            <th>{{ noticeCounterpartColumnLabel }}</th>
            <th style="width:90px">级别</th>
            <th style="width:90px">状态</th>
            <th>内容</th>
            <th style="width:170px">时间</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in noticeItems" :key="row.id" class="data-row">
            <td>
              <div class="cell-name">{{ row.title }}</div>
              <div class="cell-sub">{{ row.is_sender ? '我发出' : '发给我' }}</div>
            </td>
            <td>
              <div class="cell-name">{{ counterpart(row).username }}</div>
              <div class="cell-sub">{{ roleLabel(counterpart(row).role) }}</div>
            </td>
            <td>
              <span class="priority-tag" :class="`prio-${noticeLevelToPriority(row.level)}`">{{ noticeLevelLabel(row.level) }}</span>
            </td>
            <td>
              <span class="status-badge" :class="row.status === 'read' ? 'pending' : 'active'">
                <span class="dot"></span>{{ noticeStatusLabel(row) }}
              </span>
            </td>
            <td>
              <div class="feedback-content">{{ row.content }}</div>
              <div v-if="row.is_grouped" class="cell-sub">本次群发 {{ row.recipient_count }} 人，未读 {{ row.unread_count }} 人</div>
              <div v-if="row.action_path" class="cell-sub mono">跳转: {{ row.action_path }}</div>
            </td>
            <td>
              <div class="cell-sub mono">{{ formatTime(row.created_at) }}</div>
            </td>
          </tr>
          <tr v-if="!noticeItems.length && !loading">
            <td colspan="6" class="table-empty">{{ noticeEmptyText }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    </section>

    <button v-if="canCreateFeedback" class="floating-feedback-btn" type="button" @click="showCreate">
      意见反馈
    </button>

    <el-dialog v-model="createVisible" title="意见反馈" width="560px" destroy-on-close>
      <el-form :model="createForm" label-position="top">
        <el-form-item label="反馈主题">
          <el-input v-model="createForm.subject" maxlength="200" placeholder="例如：API Key 调用失败" />
        </el-form-item>
        <el-form-item label="问题描述">
          <el-input v-model="createForm.content" type="textarea" :rows="6" maxlength="5000" show-word-limit placeholder="请描述你遇到的问题。建议包含模型名、请求时间、错误信息或请求 ID。" />
          <div class="form-hint">提交后系统会按你的账号角色自动转给对应管理员。</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn btn-ghost dialog-btn" @click="createVisible = false">取消</button>
          <button class="btn btn-accent dialog-btn" :disabled="saving" @click="handleCreate">{{ saving ? '提交中...' : '提交' }}</button>
        </div>
      </template>
    </el-dialog>

    <el-dialog v-model="replyVisible" title="回复反馈" width="560px" destroy-on-close>
      <el-form :model="replyForm" label-position="top">
        <el-form-item label="回复内容">
          <el-input v-model="replyForm.reply_content" type="textarea" :rows="6" maxlength="5000" show-word-limit placeholder="请直接回复处理结果、判断结论或下一步安排。" />
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="replyForm.close_after_reply">回复后直接关闭</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn btn-ghost dialog-btn" @click="replyVisible = false">取消</button>
          <button class="btn btn-accent dialog-btn" :disabled="saving" @click="handleReply">{{ saving ? '提交中...' : '提交回复' }}</button>
        </div>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" size="560px" :with-header="false" destroy-on-close class="feedback-detail-drawer">
      <template v-if="detailItem">
        <div class="drawer-header">
          <div>
            <div class="drawer-title">{{ detailItem.subject }}</div>
            <div class="drawer-meta">
              <span>{{ detailItem.is_sender ? '我发起' : '我收到' }}</span>
              <span>·</span>
              <span>{{ counterpart(detailItem).username }}</span>
              <span>·</span>
              <span>{{ roleLabel(counterpart(detailItem).role) }}</span>
            </div>
          </div>
          <span class="status-badge" :class="feedbackStatusClass(detailItem)">
            <span class="dot"></span>{{ feedbackStatusLabel(detailItem) }}
          </span>
        </div>

        <div class="drawer-time">创建于 {{ formatTime(detailItem.created_at) }}</div>

        <div v-if="detailLoading" class="timeline-loading">正在加载交流记录...</div>
        <div v-else class="timeline-list">
          <div v-for="message in detailItem.messages || []" :key="message.id" class="timeline-item" :class="{ mine: message.is_sender }">
            <div class="timeline-item-meta">
              <span>{{ message.sender.username }}</span>
              <span>·</span>
              <span>{{ roleLabel(message.sender.role) }}</span>
              <span>·</span>
              <span>{{ formatTime(message.created_at) }}</span>
            </div>
            <div class="timeline-bubble">{{ message.content }}</div>
          </div>
        </div>

        <div v-if="detailItem.status !== 'closed'" class="drawer-reply-box">
          <el-input
            v-model="detailReplyForm.reply_content"
            type="textarea"
            :rows="5"
            maxlength="5000"
            show-word-limit
            placeholder="继续补充处理进展、追问信息或结论。关闭前可持续来回沟通。"
          />
          <div class="drawer-reply-actions">
            <el-checkbox v-model="detailReplyForm.close_after_reply">发送后关闭</el-checkbox>
            <button class="btn btn-accent" :disabled="saving" @click="handleDetailReply">
              {{ saving ? '发送中...' : '发送回复' }}
            </button>
          </div>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="noticeVisible" title="发送系统通知" width="560px" destroy-on-close>
      <el-form :model="noticeForm" label-position="top">
        <div v-if="showTargetFilters" class="target-filter-row">
          <DarkSelect v-model="targetFilters.kind" :options="kindOptions" style="width:170px" :filterable="false" />
          <DarkSelect v-model="targetFilters.role" :options="roleFilterOptions" style="width:170px" :filterable="false" />
          <DarkSelect v-if="orgFilterOptions.length > 1" v-model="targetFilters.org_id" :options="orgFilterOptions" style="width:190px" :filterable="false" />
        </div>
        <el-form-item v-if="targetOptions.length" label="接收对象">
          <DarkSelect
            v-model="noticeForm.target_user_ids"
            :options="targetOptions"
            multiple
            placeholder="可选择多个接收对象"
            style="width:100%"
          />
          <div class="form-hint">重要通知会进入接收方顶部通知和铃铛通知中心，适合余额、停机、策略调整等信息。</div>
        </el-form-item>
        <el-form-item label="通知级别">
          <DarkSelect v-model="noticeForm.level" :options="noticeLevelOptions" style="width:100%" :filterable="false" />
        </el-form-item>
        <el-form-item label="标题">
          <el-input v-model="noticeForm.title" maxlength="200" placeholder="一句话概括通知主题" />
        </el-form-item>
        <el-form-item label="内容">
          <el-input v-model="noticeForm.content" type="textarea" :rows="5" maxlength="5000" show-word-limit placeholder="请写清楚通知内容、影响范围和处理要求。" />
        </el-form-item>
        <el-form-item label="跳转页面">
          <el-input v-model="noticeForm.action_path" maxlength="255" placeholder="可选，例如 /usage、/payment、/feedback" />
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn btn-ghost dialog-btn" @click="noticeVisible = false">取消</button>
          <button class="btn btn-accent dialog-btn" :disabled="saving" @click="handleCreateNotice">{{ saving ? '提交中...' : '发送通知' }}</button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DarkSelect from '../components/DarkSelect.vue'
import { closeFeedback, createFeedback, createSystemNotice, getFeedbackDetail, getFeedbackList, getFeedbackTargets, getSystemNoticeList, markSystemNoticeRead, replyFeedback } from '../api'
import { useUserStore } from '../stores/user'
import { useRoute, useRouter } from 'vue-router'
import { formatServerDateTime } from '../utils/datetime'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const loading = ref(false)
const saving = ref(false)
const activeView = ref('feedback')
const items = ref([])
const noticeItems = ref([])
const targets = ref([])
const box = ref('all')
const status = ref('')
const noticeBox = ref('all')
const noticeStatus = ref('')
const createVisible = ref(false)
const replyVisible = ref(false)
const noticeVisible = ref(false)
const activeItem = ref(null)
const detailVisible = ref(false)
const detailLoading = ref(false)
const detailItem = ref(null)
const faqCategory = ref('all')
const openFaqIds = ref(['first-call'])
const LOAD_TIMEOUT_MS = 12000
const FEEDBACK_POLL_INTERVAL_MS = 15000
const initialized = ref(false)
let loadingGuard = null
let feedbackPollTimer = null

const createForm = reactive({ target_user_id: '', target_user_ids: [], subject: '', content: '', priority: 'normal' })
const replyForm = reactive({ reply_content: '', close_after_reply: false })
const detailReplyForm = reactive({ reply_content: '', close_after_reply: false })
const noticeForm = reactive({ target_user_ids: [], level: 'warning', title: '', content: '', action_path: '' })
const targetFilters = reactive({ kind: '', role: '', org_id: '' })

const faqCategoryOptions = [
  { value: 'all', label: '全部' },
  { value: 'start', label: '快速接入' },
  { value: 'key', label: 'API Key' },
  { value: 'billing', label: '计费与余额' },
  { value: 'failure', label: '调用失败' },
  { value: 'task', label: '异步任务' },
  { value: 'org', label: '组织账号' },
]

const faqItems = [
  {
    id: 'first-call',
    category: 'start',
    question: '如何完成第一次 API 调用？',
    answer: [
      '先进入 API 密钥创建一个可用 Key，然后到接入文档选择你要调用的模型。',
      '文档会展示请求地址、请求头和示例参数。调用时需要带上 Authorization: Bearer 你的 API Key。',
      '如果只是想验证模型是否可用，可以先去测试广场试跑，再复制对应的接入方式。',
    ],
    links: [
      { label: '去创建 API Key', to: '/keys' },
      { label: '查看接入文档', to: '/docs' },
      { label: '去测试广场', to: '/playground' },
    ],
  },
  {
    id: 'key-configured',
    category: 'key',
    question: 'API Key 在哪里创建？为什么我调用时提示未配置？',
    answer: [
      '进入 API 密钥页面创建密钥，并确认密钥状态是启用。',
      '如果你的密钥绑定了模型权限，还需要确认它允许调用当前模型。',
      '组织账号还需要确认组织余额正常，并且你的用户账号没有被禁用。',
    ],
    links: [{ label: '查看 API 密钥', to: '/keys' }],
  },
  {
    id: 'endpoint',
    category: 'start',
    question: '平台的接口地址在哪里看？',
    answer: [
      '进入接入文档，选择具体模型后，页面会展示该模型的接口地址、请求格式、请求头和示例。',
      '不同模型可能支持不同能力，比如文本、图片、视频、向量或异步任务，建议以模型详情页展示的接口为准。',
    ],
    links: [{ label: '查看接入文档', to: '/docs' }],
  },
  {
    id: 'billing-mode',
    category: 'billing',
    question: '为什么有些模型不是按 Token 计费？',
    answer: [
      '平台支持多种计费方式，不只按 Token。',
      '常见方式包括按 Token、按次和按秒。图片生成、视频任务或长耗时任务可能不是 Token 计费。',
      '最终以模型市场和接入文档里展示的公开计费方式为准。',
    ],
    links: [
      { label: '查看模型市场', to: '/models' },
      { label: '查看接入文档', to: '/docs' },
    ],
  },
  {
    id: 'single-cost',
    category: 'billing',
    question: '怎么查看一次调用具体扣了多少钱？',
    answer: [
      '进入使用记录，可以看到请求模型、状态、计费模式、费用、总耗时和时间。',
      '如果你想核对余额变化，可以结合账单或充值中心查看账户流水。',
    ],
    links: [
      { label: '查看使用记录', to: '/usage' },
      { label: '查看充值中心', to: '/payment' },
    ],
  },
  {
    id: 'request-failed',
    category: 'failure',
    question: '为什么我的请求失败了？',
    answer: [
      '先到使用记录找到失败请求，查看错误原因。',
      '常见原因包括余额不足、API Key 无效、模型不可用、参数格式错误、请求超时、异步任务尚未完成。',
      '如果错误信息看不懂，可以复制请求 ID 和错误内容提交反馈。',
    ],
    links: [{ label: '查看使用记录', to: '/usage' }],
  },
  {
    id: 'insufficient-balance',
    category: 'billing',
    question: '为什么提示余额不足？',
    answer: [
      '个人账号余额不足时，需要去充值中心充值。',
      '组织成员调用时通常扣组织余额，如果组织余额不足，需要联系组织管理员充值或调整账户权限。',
    ],
    links: [{ label: '去充值中心', to: '/payment' }],
  },
  {
    id: 'model-unavailable',
    category: 'failure',
    question: '模型市场里能看到模型，为什么调用不了？',
    answer: [
      '可能是模型未发布或已下线、API Key 没有权限、账户余额不足，或模型对应供应商暂时不可用。',
      '建议先在测试广场验证模型。如果测试也失败，再查看使用记录里的错误原因。',
    ],
    links: [
      { label: '去测试广场', to: '/playground' },
      { label: '查看使用记录', to: '/usage' },
    ],
  },
  {
    id: 'async-task-result',
    category: 'task',
    question: '图片或视频任务提交后，结果在哪里看？',
    answer: [
      '图片、视频这类任务可能是异步任务。提交成功后会返回任务 ID。',
      '你可以进入任务中心查看任务状态，也可以按文档里的查询接口用 task_id 获取结果。',
    ],
    links: [
      { label: '查看任务中心', to: '/task-center' },
      { label: '查看接入文档', to: '/docs' },
    ],
  },
  {
    id: 'success-check',
    category: 'failure',
    question: '如何判断我的接口是否调用成功？',
    answer: [
      '进入使用记录，成功请求会显示成功状态、费用、总耗时和时间。',
      '如果是异步任务，请同时查看任务中心，因为提交成功不一定代表最终生成成功。',
    ],
    links: [
      { label: '查看使用记录', to: '/usage' },
      { label: '查看任务中心', to: '/task-center' },
    ],
  },
  {
    id: 'zero-cost',
    category: 'billing',
    question: '为什么我在使用记录里看到费用为 0？',
    answer: [
      '可能是请求失败未计费、模型价格为 0、计费金额太小被显示为 0，或者该请求没有产生有效消费。',
      '核对金额时建议以使用记录详情和账户流水为准。',
    ],
    links: [{ label: '查看使用记录', to: '/usage' }],
  },
  {
    id: 'period-cost',
    category: 'billing',
    question: '如何查看我本月或全部时间的消费？',
    answer: [
      '进入使用记录或首页仪表盘，切换时间范围：今日、本周、本月、全部。',
      '首页适合看概览，使用记录适合查明细和定位问题。',
    ],
    links: [
      { label: '查看仪表盘', to: '/dashboard' },
      { label: '查看使用记录', to: '/usage' },
    ],
  },
  {
    id: 'org-billing',
    category: 'org',
    question: '组织成员的消费是谁扣费？',
    answer: [
      '组织成员调用模型时，通常从组织余额中扣费。',
      '组织管理员可以在组织相关页面查看成员、余额和组织消费情况。',
    ],
    links: [{ label: '查看用户管理', to: '/users' }],
  },
  {
    id: 'org-members',
    category: 'org',
    question: '我是组织管理员，怎么管理成员？',
    answer: [
      '进入用户管理，可以添加成员、编辑用户、禁用用户或删除用户。',
      '如果成员无法调用模型，优先检查用户状态、组织余额和 API Key 配置。',
    ],
    links: [{ label: '查看用户管理', to: '/users' }],
  },
  {
    id: 'model-available',
    category: 'start',
    question: '如何确认某个模型当前是否可用？',
    answer: [
      '先看模型市场或接入文档中该模型是否已发布，再去测试广场发起一次测试。',
      '如果测试失败，再到使用记录查看错误原因。',
    ],
    links: [
      { label: '查看模型市场', to: '/models' },
      { label: '去测试广场', to: '/playground' },
    ],
  },
  {
    id: 'submit-feedback',
    category: 'failure',
    question: '遇到问题怎么反馈？',
    answer: [
      '点击右下角意见反馈，填写主题和描述后提交。',
      '建议附上模型名、请求时间、错误信息或请求 ID，这样管理员更容易定位。',
    ],
  },
]

const statusOptions = [
  { value: '', label: '全部状态' },
  { value: 'open', label: '待处理' },
  { value: 'replied', label: '已回复' },
  { value: 'closed', label: '已关闭' },
]
const noticeStatusOptions = [
  { value: '', label: '全部状态' },
  { value: 'active', label: '未读' },
  { value: 'read', label: '已读' },
]

const priorityOptions = [
  { value: 'normal', label: '普通' },
  { value: 'high', label: '重要' },
  { value: 'urgent', label: '紧急' },
]
const noticeLevelOptions = [
  { value: 'info', label: '普通通知' },
  { value: 'warning', label: '重要提醒' },
  { value: 'error', label: '紧急告警' },
]

const pageDesc = computed(() => {
  if (userStore.isSuperAdmin) return '处理下级反馈，并向组织或成员下发系统通知'
  if (userStore.isOrgAdmin) return '处理成员反馈，必要时向超级管理员升级反馈，并接收系统通知'
  return '向上反馈问题，并接收系统通知'
})
const canOpenAdminWorkbench = computed(() => userStore.isSuperAdmin || userStore.isOrgAdmin)
const showAdminWorkbench = computed(() => canOpenAdminWorkbench.value)
const allowMultiTarget = computed(() => userStore.isOrgAdmin)
const canSendSystemNotice = computed(() => userStore.isSuperAdmin)
const canCreateFeedback = computed(() => !userStore.isSuperAdmin)
const filteredFaqItems = computed(() => {
  if (faqCategory.value === 'all') return faqItems
  return faqItems.filter(item => item.category === faqCategory.value)
})
const feedbackPrimaryColumnLabel = computed(() => {
  if (userStore.isSuperAdmin) return '反馈主题'
  if (userStore.isOrgAdmin) return '反馈主题'
  return '反馈主题'
})
const feedbackCounterpartColumnLabel = computed(() => {
  if (userStore.isSuperAdmin) return '反馈来源'
  return '对方'
})
const feedbackEmptyText = computed(() => {
  if (userStore.isSuperAdmin) return '暂无下级反馈'
  return '暂无反馈记录'
})
const noticePrimaryColumnLabel = computed(() => (userStore.isSuperAdmin ? '通知主题' : '通知标题'))
const noticeCounterpartColumnLabel = computed(() => (userStore.isSuperAdmin ? '接收对象' : '发送方'))
const noticeEmptyText = computed(() => (userStore.isSuperAdmin ? '暂无通知记录' : '暂无收到的系统通知'))
const currentStatus = computed({
  get: () => (activeView.value === 'feedback' ? status.value : noticeStatus.value),
  set: value => {
    if (activeView.value === 'feedback') status.value = value
    else noticeStatus.value = value
  },
})
const currentStatusOptions = computed(() => {
  if (activeView.value === 'feedback') {
    if (userStore.isSuperAdmin) {
      return [
        { value: '', label: '全部状态' },
        { value: 'open', label: '待处理' },
        { value: 'replied', label: '已回复' },
        { value: 'closed', label: '已关闭' },
      ]
    }
    if (userStore.isOrgAdmin) return statusOptions
    return [
      { value: '', label: '全部状态' },
      { value: 'open', label: '待处理' },
      { value: 'replied', label: '已回复' },
      { value: 'closed', label: '已关闭' },
    ]
  }
  if (!userStore.isSuperAdmin) {
    return [
      { value: '', label: '全部状态' },
      { value: 'active', label: '未读' },
      { value: 'read', label: '已读' },
    ]
  }
  return noticeStatusOptions
})
const showTargetFilters = computed(() => userStore.isSuperAdmin || userStore.isOrgAdmin)
const kindOptions = computed(() => {
  if (userStore.isSuperAdmin) {
    return [
      { value: '', label: '全部类型' },
      { value: 'group', label: '群发目标' },
      { value: 'user', label: '个人目标' },
    ]
  }
  if (userStore.isOrgAdmin) {
    return [
      { value: '', label: '全部类型' },
      { value: 'group', label: '群发目标' },
      { value: 'up', label: '超级管理员' },
      { value: 'member', label: '本组织成员' },
    ]
  }
  return [{ value: '', label: '全部类型' }]
})
const roleFilterOptions = computed(() => {
  if (userStore.isSuperAdmin) {
    return [
      { value: '', label: '全部角色' },
      { value: 'super_admin', label: '超级管理员' },
      { value: 'org_admin', label: '组织管理员' },
      { value: 'user', label: '普通用户' },
    ]
  }
  if (userStore.isOrgAdmin) {
    return [
      { value: '', label: '全部角色' },
      { value: 'super_admin', label: '超级管理员' },
      { value: 'org_admin', label: '组织管理员' },
      { value: 'user', label: '普通用户' },
    ]
  }
  return [{ value: '', label: '全部角色' }]
})
const orgFilterOptions = computed(() => {
  if (!userStore.isSuperAdmin) return []
  const orgMap = new Map()
  targets.value.forEach(item => {
    if (item.org_id && item.org_name && !orgMap.has(item.org_id)) orgMap.set(item.org_id, item.org_name)
  })
  return [
    { value: '', label: '全部组织' },
    ...Array.from(orgMap.entries()).map(([value, label]) => ({ value, label })),
  ]
})
const targetOptions = computed(() => {
  return targets.value.filter(item => {
    if (targetFilters.kind) {
      if (targetFilters.kind === 'group' && !String(item.kind || '').startsWith('group')) return false
      if (targetFilters.kind === 'user' && item.kind !== 'user') return false
      if (targetFilters.kind === 'up' && item.role !== 'super_admin') return false
      if (targetFilters.kind === 'member' && !(item.kind === 'user' && item.role !== 'super_admin')) return false
    }
    if (targetFilters.role && item.role !== targetFilters.role) return false
    if (targetFilters.org_id && item.org_id !== targetFilters.org_id) return false
    return true
  })
})
const createTargetModel = computed({
  get() {
    return allowMultiTarget.value ? createForm.target_user_ids : createForm.target_user_id
  },
  set(value) {
    if (allowMultiTarget.value) {
      createForm.target_user_ids = Array.isArray(value) ? value : value ? [value] : []
      createForm.target_user_id = ''
      return
    }
    createForm.target_user_id = typeof value === 'string' ? value : ''
    createForm.target_user_ids = []
  },
})
const targetHint = computed(() => {
  if (userStore.isSuperAdmin) return '可群发给所有人、所有组织、部分组织，也可单发或多发给具体用户。'
  if (userStore.isOrgAdmin) return '新建反馈只用于升级给超级管理员；成员问题请在收到的反馈线程里直接回复。'
  return '组织成员只能选本组织管理员；没有组织的普通用户只能选超级管理员。'
})
const feedbackAttentionRows = computed(() => items.value.filter(row => row.has_new_message))
const feedbackAttentionTitle = computed(() => {
  const count = feedbackAttentionRows.value.length
  if (!count) return ''
  if (userStore.isSuperAdmin || userStore.isOrgAdmin) {
    return count === 1 ? '有 1 条反馈待你处理' : `有 ${count} 条反馈待你处理`
  }
  return count === 1 ? '有 1 条反馈收到了新回复' : `有 ${count} 条反馈收到了新回复`
})
const feedbackAttentionText = computed(() => {
  const rows = feedbackAttentionRows.value.slice(0, 2)
  if (!rows.length) return ''
  return rows
    .map(row => `「${row.subject}」${row.last_message_preview ? `：${row.last_message_preview}` : ''}`)
    .join('；')
})

function roleLabel(role) {
  return { super_admin: '超级管理员', org_admin: '组织管理员', user: '普通用户', batch: '群发批次' }[role] || role
}

function statusLabel(value) {
  return { open: '待处理', replied: '已回复', closed: '已关闭' }[value] || value
}

function statusClass(value) {
  return value === 'open' ? 'active' : value === 'replied' ? 'pending' : 'muted'
}

function feedbackStatusLabel(row) {
  if (!row) return '--'
  if (row.status === 'closed') return '已关闭'
  if (row.has_new_message) return row.is_sender ? '有新回复' : '待处理'
  if (row.status === 'replied') return row.is_sender ? '等待对方' : '已回复'
  if (row.status === 'open') return row.is_sender ? '已提交' : '待处理'
  return statusLabel(row.status)
}

function feedbackStatusClass(row) {
  if (!row) return 'muted'
  if (row.status === 'closed') return 'muted'
  if (row.has_new_message) return 'active'
  if (row.status === 'replied') return row.is_sender ? 'pending' : 'active'
  if (row.status === 'open') return row.is_sender ? 'pending' : 'active'
  return statusClass(row.status)
}

function priorityLabel(value) {
  return { normal: '普通', high: '重要', urgent: '紧急' }[value] || value
}

function noticeLevelLabel(value) {
  return { info: '通知', warning: '重要', error: '紧急' }[value] || value
}

function noticeLevelToPriority(value) {
  return value === 'error' ? 'urgent' : value === 'warning' ? 'high' : 'normal'
}

function noticeStatusLabel(row) {
  if (row.is_grouped) return row.unread_count > 0 ? '待确认' : '已读完'
  return row.status === 'read' ? '已读' : '未读'
}

function counterpart(row) {
  return row.is_sender ? row.recipient : row.sender
}

function formatTime(value) {
  return formatServerDateTime(value) || '--'
}

async function withTimeout(task, message) {
  let timer = null
  try {
    return await Promise.race([
      task,
      new Promise((_, reject) => {
        timer = window.setTimeout(() => reject(new Error(message)), LOAD_TIMEOUT_MS)
      }),
    ])
  } finally {
    if (timer) window.clearTimeout(timer)
  }
}

function feedbackRowKey(row) {
  return `${row?.id || ''}:${row?.last_message_at || row?.created_at || ''}`
}

function replaceFeedbackRow(nextRow) {
  if (!nextRow?.id) return
  const idx = items.value.findIndex(row => row.id === nextRow.id)
  if (idx === -1) return
  items.value.splice(idx, 1, { ...items.value[idx], ...nextRow })
}

function emitFeedbackReadSync() {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent('feedback-read-state-changed'))
}

function isFaqOpen(id) {
  return openFaqIds.value.includes(id)
}

function toggleFaq(id) {
  if (isFaqOpen(id)) {
    openFaqIds.value = openFaqIds.value.filter(item => item !== id)
    return
  }
  openFaqIds.value = [...openFaqIds.value, id]
}

function setFaqCategory(value) {
  faqCategory.value = value
}

function goPath(path) {
  if (!path) return
  router.push(path)
}

async function loadTargets() {
  try {
    targets.value = await withTimeout(getFeedbackTargets(), '接收对象加载超时')
  } catch (error) {
    targets.value = []
    console.warn('FeedbackCenter targets load failed:', error)
  }
}

async function fetchFeedbackRows() {
  return await withTimeout(
    getFeedbackList({ box: box.value, status: status.value || undefined }),
    '反馈记录加载超时'
  )
}

async function load() {
  loading.value = true
  if (loadingGuard) window.clearTimeout(loadingGuard)
  loadingGuard = window.setTimeout(() => {
    loading.value = false
  }, 1800)
  try {
    if (activeView.value === 'feedback') {
      items.value = await fetchFeedbackRows()
      return
    }
    noticeItems.value = await withTimeout(
      getSystemNoticeList({ box: noticeBox.value, status: noticeStatus.value || undefined }),
      '系统通知加载超时'
    )
  } catch (error) {
    if (activeView.value === 'feedback') items.value = []
    else noticeItems.value = []
    console.warn('FeedbackCenter load failed:', error)
  } finally {
    if (loadingGuard) {
      window.clearTimeout(loadingGuard)
      loadingGuard = null
    }
    loading.value = false
  }
}

async function refreshFeedbackLive() {
  if (!initialized.value || activeView.value !== 'feedback' || loading.value || detailLoading.value) return
  if (typeof document !== 'undefined' && document.hidden) return
  try {
    const previousRows = items.value
    const previousMap = new Map(previousRows.map(row => [row.id, feedbackRowKey(row)]))
    const nextRows = await fetchFeedbackRows()
    items.value = nextRows

    if (detailVisible.value && detailItem.value?.id) {
      const nextCurrent = nextRows.find(row => row.id === detailItem.value.id)
      if (nextCurrent && feedbackRowKey(nextCurrent) !== feedbackRowKey(detailItem.value)) {
        detailItem.value = await getFeedbackDetail(detailItem.value.id)
        replaceFeedbackRow(detailItem.value)
        emitFeedbackReadSync()
        ElMessage.info('当前反馈有新消息，已自动更新')
      }
    }

    const changedAttentionRows = nextRows.filter(row => {
      if (!row.has_new_message) return false
      const previousKey = previousMap.get(row.id)
      return Boolean(previousKey && previousKey !== feedbackRowKey(row))
    })
    if (changedAttentionRows.length && !detailVisible.value) {
      const count = changedAttentionRows.length
      ElMessage.warning(
        count === 1
          ? `${userStore.isSuperAdmin || userStore.isOrgAdmin ? '收到新的追问' : '收到新的回复'}：${changedAttentionRows[0].subject}`
          : `有 ${count} 条反馈出现了新消息`
      )
    }
  } catch (error) {
    console.warn('FeedbackCenter live refresh failed:', error)
  }
}

async function focusLatestFeedback() {
  const latest = feedbackAttentionRows.value[0]
  if (!latest) return
  await openDetail(latest)
}

async function initializePage() {
  if (!userStore.user && userStore.token) {
    await userStore.fetchUser()
  }

  activeView.value = 'feedback'
  if (userStore.isSuperAdmin) box.value = 'inbox'
  else if (userStore.isOrgAdmin) box.value = 'all'
  else box.value = 'sent'

  status.value = ''
  noticeBox.value = userStore.isSuperAdmin ? 'sent' : 'inbox'
  noticeStatus.value = ''

  await Promise.allSettled([loadTargets(), load()])
  initialized.value = true
  await openDetailFromRoute()
}

async function switchView(view) {
  activeView.value = view
  if (view === 'feedback') {
    if (userStore.isSuperAdmin) box.value = 'inbox'
    else if (!userStore.isOrgAdmin) box.value = 'sent'
    status.value = ''
  } else {
    if (userStore.isSuperAdmin) noticeBox.value = 'sent'
    else noticeBox.value = 'inbox'
    noticeStatus.value = ''
  }
  await load()
}

function showCreate() {
  Object.assign(createForm, {
    target_user_id: '',
    target_user_ids: [],
    subject: '',
    content: '',
    priority: 'normal',
  })
  createVisible.value = true
}

function showNoticeCreate() {
  targetFilters.kind = ''
  targetFilters.role = ''
  targetFilters.org_id = ''
  Object.assign(noticeForm, {
    target_user_ids: targetOptions.value[0]?.value ? [targetOptions.value[0].value] : [],
    level: 'warning',
    title: '',
    content: '',
    action_path: '',
  })
  noticeVisible.value = true
}

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  detailItem.value = row
  detailReplyForm.reply_content = ''
  detailReplyForm.close_after_reply = false
  try {
    detailItem.value = await getFeedbackDetail(row.id)
    replaceFeedbackRow(detailItem.value)
    emitFeedbackReadSync()
  } finally {
    detailLoading.value = false
  }
}

async function openDetailFromRoute() {
  const feedbackId = typeof route.query.id === 'string' ? route.query.id : ''
  if (!feedbackId || activeView.value !== 'feedback') return
  detailVisible.value = true
  detailLoading.value = true
  detailReplyForm.reply_content = ''
  detailReplyForm.close_after_reply = false
  try {
    detailItem.value = await getFeedbackDetail(feedbackId)
    replaceFeedbackRow(detailItem.value)
    emitFeedbackReadSync()
  } catch (error) {
    detailVisible.value = false
    console.warn('FeedbackCenter detail route open failed:', error)
  } finally {
    detailLoading.value = false
  }
}

async function handleCreate() {
  if (!createForm.subject.trim() || !createForm.content.trim()) return ElMessage.warning('请填写主题和内容')
  saving.value = true
  try {
    const res = await createFeedback({
      target_user_id: null,
      target_user_ids: [],
      subject: createForm.subject.trim(),
      content: createForm.content.trim(),
      priority: 'normal',
    })
    createVisible.value = false
    ElMessage.success(res?.created_count > 1 ? `已群发 ${res.created_count} 条反馈` : '反馈已提交')
    activeView.value = 'feedback'
    status.value = ''
    if (!userStore.isSuperAdmin) box.value = 'sent'
    if (showAdminWorkbench.value) {
      await load()
    }
  } finally {
    saving.value = false
  }
}

function openReply(row) {
  activeItem.value = row
  Object.assign(replyForm, { reply_content: '', close_after_reply: false })
  replyVisible.value = true
}

async function handleReply() {
  if (!activeItem.value) return
  if (!replyForm.reply_content.trim()) return ElMessage.warning('请填写回复内容')
  saving.value = true
  try {
    await replyFeedback(activeItem.value.id, {
      reply_content: replyForm.reply_content.trim(),
      close_after_reply: replyForm.close_after_reply,
    })
    replyVisible.value = false
    ElMessage.success('回复已提交')
    await load()
  } finally {
    saving.value = false
  }
}

async function handleDetailReply() {
  if (!detailItem.value) return
  if (!detailReplyForm.reply_content.trim()) return ElMessage.warning('请填写回复内容')
  saving.value = true
  try {
    detailItem.value = await replyFeedback(detailItem.value.id, {
      reply_content: detailReplyForm.reply_content.trim(),
      close_after_reply: detailReplyForm.close_after_reply,
    })
    detailReplyForm.reply_content = ''
    detailReplyForm.close_after_reply = false
    await load()
    ElMessage.success(detailItem.value.status === 'closed' ? '已发送并关闭' : '回复已发送')
  } finally {
    saving.value = false
  }
}

async function handleCreateNotice() {
  if (!noticeForm.title.trim() || !noticeForm.content.trim()) return ElMessage.warning('请填写标题和内容')
  if (!noticeForm.target_user_ids.length) return ElMessage.warning('请选择接收对象')
  saving.value = true
  try {
    const res = await createSystemNotice({
      target_user_ids: noticeForm.target_user_ids.filter(Boolean),
      title: noticeForm.title.trim(),
      content: noticeForm.content.trim(),
      level: noticeForm.level,
      action_path: noticeForm.action_path.trim() || null,
    })
    noticeVisible.value = false
    ElMessage.success(res?.created_count > 1 ? `已发送 ${res.created_count} 条系统通知` : '系统通知已发送')
    if (activeView.value === 'notice') await load()
  } finally {
    saving.value = false
  }
}

async function handleMarkNoticeRead(row) {
  await markSystemNoticeRead(row.id)
  ElMessage.success('已标记为已读')
  await load()
}

function goNoticeTarget(path) {
  if (!path) return
  router.push(path)
}

async function handleClose(row) {
  await ElMessageBox.confirm('确定关闭这条反馈？关闭后仅保留查看。', '关闭反馈', { type: 'warning' })
  await closeFeedback(row.id)
  ElMessage.success('已关闭')
  await load()
  if (detailItem.value?.id === row.id) {
    detailItem.value = await getFeedbackDetail(row.id)
    replaceFeedbackRow(detailItem.value)
    emitFeedbackReadSync()
  }
}

onMounted(async () => {
  if (initialized.value) return
  await initializePage()
  feedbackPollTimer = window.setInterval(refreshFeedbackLive, FEEDBACK_POLL_INTERVAL_MS)
})

onUnmounted(() => {
  if (feedbackPollTimer) {
    window.clearInterval(feedbackPollTimer)
    feedbackPollTimer = null
  }
})

watch(() => route.query.id, async (value, prev) => {
  if (!initialized.value || value === prev || typeof value !== 'string' || !value) return
  await openDetailFromRoute()
})

watch(detailVisible, async value => {
  if (value || typeof route.query.id !== 'string') return
  const nextQuery = { ...route.query }
  delete nextQuery.id
  await router.replace({ path: route.path, query: nextQuery })
})
</script>

<style scoped>
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}
.page-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--color-text-primary);
  margin: 0;
}
.page-desc {
  font-size: 13px;
  color: var(--color-text-muted);
  margin-top: 2px;
}
.help-hero {
  padding: 18px 20px;
  margin-bottom: 14px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
}
.faq-categories {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.faq-category-btn {
  height: 32px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all var(--transition-fast);
}
.faq-category-btn:hover,
.faq-category-btn.active {
  border-color: var(--color-primary);
  background: var(--color-primary-bg);
  color: var(--color-primary);
}
.faq-panel,
.admin-workbench {
  margin-bottom: 16px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  overflow: hidden;
}
.faq-panel-header,
.admin-workbench-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--color-border-light);
}
.faq-panel-header h3,
.admin-workbench-header h3 {
  margin: 0;
  color: var(--color-text-primary);
  font-size: 16px;
  font-weight: 700;
}
.admin-workbench-header p {
  margin-top: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
}
.faq-list {
  display: flex;
  flex-direction: column;
}
.faq-item + .faq-item {
  border-top: 1px solid var(--color-border-light);
}
.faq-question {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  min-height: 54px;
  padding: 0 20px;
  border: none;
  background: transparent;
  color: var(--color-text-primary);
  font-size: 14px;
  font-weight: 650;
  text-align: left;
  cursor: pointer;
  transition: background var(--transition-fast), color var(--transition-fast);
}
.faq-question:hover {
  background: var(--color-bg-hover);
  color: var(--color-primary);
}
.faq-chevron {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 999px;
  color: var(--color-primary);
  background: var(--color-primary-bg);
  flex: 0 0 auto;
}
.faq-answer {
  padding: 0 20px 18px;
  color: var(--color-text-secondary);
  font-size: 13px;
  line-height: 1.7;
}
.faq-answer p + p {
  margin-top: 6px;
}
.faq-links {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.faq-link-btn {
  height: 30px;
  padding: 0 10px;
  border-radius: 6px;
  border: 1px solid rgba(124, 58, 237, 0.24);
  background: #fff;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
  transition: background var(--transition-fast), border-color var(--transition-fast);
}
.faq-link-btn:hover {
  border-color: var(--color-primary);
  background: var(--color-primary-bg);
}
.faq-empty {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 24px 20px;
  color: var(--color-text-muted);
  font-size: 13px;
}
.floating-feedback-btn {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 40;
  height: 42px;
  padding: 0 18px;
  border: 1px solid var(--color-primary);
  border-radius: 999px;
  background: var(--color-primary);
  color: #fff;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 10px 28px rgba(124, 58, 237, 0.22);
  transition: transform var(--transition-fast), box-shadow var(--transition-fast), opacity var(--transition-fast);
}
.floating-feedback-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 14px 34px rgba(124, 58, 237, 0.26);
}
.feedback-activity-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 14px;
  padding: 14px 16px;
  border-radius: 14px;
  border: 1px solid rgba(245, 158, 11, 0.24);
  background:
    linear-gradient(135deg, rgba(255, 247, 237, 0.96), rgba(255, 251, 235, 0.98)),
    radial-gradient(circle at top right, rgba(251, 191, 36, 0.14), transparent 45%);
  box-shadow: 0 10px 28px rgba(245, 158, 11, 0.08);
}
.feedback-activity-main {
  min-width: 0;
}
.feedback-activity-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  color: #92400e;
}
.feedback-activity-dot {
  width: 9px;
  height: 9px;
  border-radius: 999px;
  background: #f59e0b;
  box-shadow: 0 0 0 6px rgba(245, 158, 11, 0.14);
}
.feedback-activity-text {
  margin-top: 6px;
  font-size: 13px;
  line-height: 1.6;
  color: #9a3412;
  word-break: break-word;
}
.feedback-activity-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.feedback-content {
  color: var(--color-text-primary);
  line-height: 1.55;
  word-break: break-word;
}
.clickable-row { cursor: pointer; }
.clickable-row:hover { background: rgba(99, 102, 241, 0.03); }
.clickable-row.has-new-message {
  background: rgba(245, 158, 11, 0.06);
}
.message-chip {
  display: inline-flex;
  align-items: center;
  margin-left: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(245, 158, 11, 0.12);
  color: #b45309;
  font-size: 11px;
  font-weight: 700;
}
.reply-box {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--color-bg-hover);
  border: 1px solid var(--color-border-light);
  color: var(--color-text-secondary);
}
.reply-title {
  margin-bottom: 4px;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary);
}
.drawer-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--color-border);
}
.drawer-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.drawer-meta,
.drawer-time,
.timeline-item-meta,
.timeline-loading {
  font-size: 12px;
  color: var(--color-text-muted);
}
.drawer-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  flex-wrap: wrap;
}
.drawer-time {
  margin-top: 12px;
}
.timeline-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-top: 18px;
}
.timeline-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.timeline-item.mine {
  align-items: flex-end;
}
.timeline-bubble {
  max-width: 100%;
  padding: 12px 14px;
  border-radius: 12px;
  background: #f8fafc;
  border: 1px solid var(--color-border);
  color: var(--color-text-primary);
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}
.timeline-item.mine .timeline-bubble {
  background: #eef2ff;
  border-color: #c7d2fe;
}
.drawer-reply-box {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--color-border);
}
.drawer-reply-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
}
.priority-tag {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}
.priority-tag.prio-normal { background: #eef2ff; color: #4f46e5; }
.priority-tag.prio-high { background: #fff7ed; color: #c2410c; }
.priority-tag.prio-urgent { background: #fff1f2; color: #e11d48; }
.mono { font-family: var(--font-mono); }
.form-hint {
  margin-top: 6px;
  font-size: 12px;
  color: var(--color-text-muted);
}
.admin-workbench-controls {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-left: auto;
  flex-wrap: wrap;
}
.view-switch {
  display: inline-flex;
  padding: 3px;
  border-radius: 8px;
  background: #fff;
  border: 1px solid var(--color-border);
}
.view-switch-btn {
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  padding: 6px 12px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.16s ease;
}
.view-switch-btn.active {
  background: var(--color-primary);
  color: #fff;
}
.toolbar-filters {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 32px;
  padding: 0 12px;
  border-radius: 6px;
  border: 1px solid var(--color-border);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.12s;
  white-space: nowrap;
  font-family: var(--font-sans);
}
.btn:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.btn-accent {
  background: var(--color-primary);
  color: #fff;
  border-color: var(--color-primary);
}
.btn-accent:hover:not(:disabled) {
  opacity: 0.9;
  color: #fff;
}
.btn-ghost {
  background: #fff;
  color: var(--color-text-secondary);
}
.btn-ghost:hover:not(:disabled) {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 8px;
}
.dialog-btn {
  min-width: 96px;
  justify-content: center;
}
.btn-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  font-size: 12px;
  line-height: 1;
}
.notice-metrics {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}
.metric-card {
  padding: 14px 16px;
  border-radius: 14px;
  background: #fff;
  border: 1px solid var(--color-border-light);
}
.metric-label {
  font-size: 12px;
  color: var(--color-text-muted);
}
.metric-value {
  margin-top: 6px;
  font-size: 24px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.metric-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--color-text-secondary);
}
.feedback-table-card {
  position: relative;
  overflow: hidden;
}
.loading-inline {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px 0;
}
.loading-inline-track {
  position: relative;
  flex: 1;
  height: 4px;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(124, 58, 237, 0.08);
}
.loading-inline-bar {
  position: absolute;
  inset: 0 auto 0 -35%;
  width: 35%;
  border-radius: inherit;
  background: linear-gradient(90deg, rgba(124, 58, 237, 0.1) 0%, var(--color-primary) 50%, rgba(124, 58, 237, 0.1) 100%);
  animation: feedback-slide 1.2s ease-in-out infinite;
}
.loading-inline-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  white-space: nowrap;
}
.skeleton-list {
  padding: 12px 16px 4px;
}
.skeleton-row {
  display: grid;
  grid-template-columns: 2.4fr 1.1fr 0.7fr 1.5fr;
  gap: 14px;
  padding: 10px 0;
}
.skeleton-block {
  display: block;
  height: 12px;
  border-radius: 999px;
  background: linear-gradient(90deg, rgba(148, 163, 184, 0.12) 0%, rgba(148, 163, 184, 0.24) 50%, rgba(148, 163, 184, 0.12) 100%);
  background-size: 200% 100%;
  animation: feedback-shimmer 1.4s ease-in-out infinite;
}
.skeleton-block.w-lg { width: 88%; }
.skeleton-block.w-md { width: 72%; }
.skeleton-block.w-sm { width: 58%; }
.skeleton-block.w-xs { width: 44%; }
.data-table {
  transition: opacity 0.15s ease;
}
.data-table.is-loading {
  opacity: 0.72;
}
.target-filter-row {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
@keyframes feedback-slide {
  0% { transform: translateX(0); }
  100% { transform: translateX(380%); }
}
@keyframes feedback-shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}
@media (max-width: 960px) {
  .admin-workbench-header {
    justify-content: flex-start;
  }
  .admin-workbench-controls {
    margin-left: 0;
    justify-content: flex-start;
  }
  .admin-workbench-header {
    align-items: flex-start;
    flex-direction: column;
  }
}
@media (max-width: 720px) {
  .toolbar-filters,
  .toolbar-actions,
  .admin-workbench-controls,
  .notice-metrics {
    width: 100%;
  }
  .notice-metrics {
    grid-template-columns: 1fr;
  }
  .help-hero,
  .faq-panel-header,
  .admin-workbench-header {
    padding: 14px;
  }
  .faq-question {
    padding: 0 14px;
  }
  .faq-answer {
    padding: 0 14px 16px;
  }
  .floating-feedback-btn {
    right: 16px;
    bottom: 16px;
  }
}
</style>
