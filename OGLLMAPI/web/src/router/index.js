import { createRouter, createWebHashHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'Landing',
    component: () => import('../views/LandingPage.vue'),
    meta: { noAuth: true },
  },
  {
    path: '/landing',
    name: 'LandingAlias',
    component: () => import('../views/LandingPage.vue'),
    meta: { noAuth: true },
  },
  {
    path: '/login',
    component: () => import('../views/Login.vue'),
    meta: { noAuth: true },
  },
  {
    path: '/terms',
    component: () => import('../views/LegalDocument.vue'),
    meta: { noAuth: true, title: '用户服务协议' },
  },
  {
    path: '/privacy',
    component: () => import('../views/LegalDocument.vue'),
    meta: { noAuth: true, title: '隐私政策' },
  },
  {
    path: '/billing-terms',
    component: () => import('../views/LegalDocument.vue'),
    meta: { noAuth: true, title: '充值与退款规则' },
  },
  {
    path: '/',
    component: () => import('../views/Layout.vue'),
    children: [
      { path: 'dashboard', component: () => import('../views/Dashboard.vue'), meta: { title: '概览', titleKey: 'page.dashboard' } },
      { path: 'channels', component: () => import('../views/Channels.vue'), meta: { title: '供应商管理', titleKey: 'page.channels', requireRole: 'super_admin' } },
      { path: 'published-models', component: () => import('../views/PublishedModels.vue'), meta: { title: '模型管理', titleKey: 'page.publishedModels', requireRole: 'super_admin' } },
      { path: 'organizations', component: () => import('../views/Organizations.vue'), meta: { title: '组织管理', titleKey: 'page.organizations', requireRole: 'super_admin' } },
      { path: 'payment-admin', component: () => import('../views/PaymentAdmin.vue'), meta: { title: '支付管理', titleKey: 'page.paymentAdmin', requireRole: 'super_admin' } },
      { path: 'recharge-ledger', redirect: '/account-ledger' },
      { path: 'account-ledger', component: () => import('../views/AccountLedger.vue'), meta: { title: '财务流水', titleKey: 'page.accountLedger', requireRole: 'super_admin' } },
      { path: 'distribution', component: () => import('../views/Distribution.vue'), meta: { title: '分销管理', titleKey: 'page.distribution', requirePermission: 'distribution.access' } },
      { path: 'invite-admin', component: () => import('../views/InviteAdmin.vue'), meta: { title: '用户裂变', titleKey: 'page.inviteAdmin', requireRole: 'super_admin' } },
      { path: 'profit', redirect: '/dashboard' },
      { path: 'reconciliation', redirect: '/alerts', meta: { requireRole: 'super_admin' } },
      { path: 'audit', component: () => import('../views/AuditLog.vue'), meta: { title: '审计日志', titleKey: 'page.auditLog', requireRole: 'super_admin' } },
      { path: 'settings', component: () => import('../views/Settings.vue'), meta: { title: '系统设置', titleKey: 'page.settings', requireRole: 'super_admin' } },
      { path: 'alerts', component: () => import('../views/AlertCenter.vue'), meta: { title: '告警中心', titleKey: 'page.alertCenter', requireRole: 'super_admin' } },
      { path: 'subscriptions', component: () => import('../views/Subscriptions.vue'), meta: { title: '订阅管理', titleKey: 'page.subscriptions', requireRole: 'super_admin' } },
      { path: 'task-center', component: () => import('../views/TaskCenter.vue'), meta: { title: '任务中心', titleKey: 'page.taskCenter' } },
      { path: 'users', component: () => import('../views/Users.vue'), meta: { title: '用户管理', titleKey: 'page.users', requireRole: 'admin' } },
      { path: 'model-policy', component: () => import('../views/ModelPolicy.vue'), meta: { title: '模型权限', titleKey: 'page.modelPolicy', requireRole: 'admin' } },
      { path: 'keys', component: () => import('../views/ApiKeys.vue'), meta: { title: 'API密钥', titleKey: 'page.apiKeys' } },
      { path: 'usage', component: () => import('../views/Usage.vue'), meta: { title: '使用记录', titleKey: 'page.usageStats' } },
      { path: 'usage-analytics', component: () => import('../views/UsageAnalytics.vue'), meta: { title: '使用分析', titleKey: 'page.usageAnalytics' } },
      { path: 'models', name: 'ModelMarket', component: () => import('../views/ModelMarket.vue'), meta: { title: '模型市场', titleKey: 'page.modelMarket' } },
      { path: 'docs', component: () => import('../views/ApiDocs.vue'), meta: { title: '接入文档', titleKey: 'page.apiDocs' } },
      { path: 'playground', component: () => import('../views/Playground.vue'), meta: { title: '测试广场', titleKey: 'page.playground' } },
      { path: 'payment', component: () => import('../views/PaymentView.vue'), meta: { title: '充值', titleKey: 'page.payment' } },
      { path: 'my-subscription', component: () => import('../views/MySubscription.vue'), meta: { title: '我的订阅', titleKey: 'page.mySubscription' } },
      { path: 'my-invites', component: () => import('../views/MyInvites.vue'), meta: { title: '我的邀请', titleKey: 'page.myInvites', requireInviteUser: true } },
      { path: 'error-analysis', name: 'ErrorAnalysis', component: () => import('../views/ErrorAnalysis.vue'), meta: { title: '调用分析', titleKey: 'page.errorAnalysis' } },
      { path: 'feedback', component: () => import('../views/FeedbackCenter.vue'), meta: { title: '帮助与反馈', titleKey: 'page.feedbackCenter' } },
      { path: 'security-log', name: 'SecurityLog', redirect: '/audit' },
    ],
  },
]

const router = createRouter({ history: createWebHashHistory(), routes })

router.beforeEach(async (to, from, next) => {
  const token = localStorage.getItem('token')

  if (to.path === '/' && token) return next('/dashboard')
  if (to.meta.noAuth) return next()
  if (!token) return next('/login')

  // Role-based route guard
  const requireRole = to.meta.requireRole
  const requirePermission = to.meta.requirePermission
  const requireInviteUser = to.meta.requireInviteUser
  if (requireRole || requirePermission || requireInviteUser) {
    // We need to check user role from the store
    // Import dynamically to avoid circular deps
    const { useUserStore } = await import('../stores/user')
    const userStore = useUserStore()

    // Ensure user is loaded
    if (!userStore.user) {
      await userStore.fetchUser()
    } else if (
      requirePermission === 'distribution.access'
      && userStore.user.role !== 'super_admin'
      && !userStore.user.distribution_permissions
    ) {
      await userStore.fetchUser({ force: true })
    }

    const role = userStore.user?.role
    if (requireRole === 'super_admin' && role !== 'super_admin') {
      return next('/dashboard')
    }
    if (requireRole === 'admin' && role !== 'super_admin' && role !== 'org_admin') {
      return next('/dashboard')
    }
    if (requirePermission === 'distribution.access' && !userStore.canAccessDistribution) {
      return next('/dashboard')
    }
    if (requireInviteUser && !userStore.canUseUserInvites) {
      return next('/dashboard')
    }
  }

  next()
})

export default router
