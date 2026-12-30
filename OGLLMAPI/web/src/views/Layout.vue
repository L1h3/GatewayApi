<template>
  <div class="layout">
    <!-- Mobile overlay -->
    <div v-if="mobileMenuOpen" class="sidebar-overlay" @click="mobileMenuOpen = false"></div>

    <!-- Sidebar -->
    <aside class="sidebar" :class="{ collapsed: isCollapse, 'mobile-open': mobileMenuOpen }">
      <!-- Brand area -->
      <div class="sidebar-brand">
        <div class="brand-logo">
          <img class="brand-logo-img" src="/og-logo.svg?v=20260423-g" alt="OG AI Center" />
        </div>
        <transition name="fade">
          <div v-if="!isCollapse" class="brand-info">
            <span class="brand-name">OG AI Center</span>
            <span class="brand-sub">{{ t('brand.tagline') }}</span>
          </div>
        </transition>
      </div>

      <nav class="sidebar-nav">
        <div class="nav-section" v-if="!isCollapse">{{ t('nav.overview') }}</div>
        <router-link to="/dashboard" class="nav-item" :class="{ active: $route.path === '/dashboard' }" @click="closeMobileMenu">
          <el-icon><Odometer /></el-icon>
          <span v-if="!isCollapse">{{ t('nav.dashboard') }}</span>
        </router-link>

        <template v-if="userStore.isSuperAdmin">
          <!-- 开发 -->
          <div class="nav-section" v-if="!isCollapse">{{ t('nav.dev') }}</div>
          <router-link to="/channels" class="nav-item" :class="{ active: $route.path === '/channels' }" @click="closeMobileMenu">
            <el-icon><Connection /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.channels') }}</span>
          </router-link>
          <router-link to="/published-models" class="nav-item" :class="{ active: $route.path === '/published-models' }" @click="closeMobileMenu">
            <el-icon><Grid /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.publishedModels') }}</span>
          </router-link>
          <router-link to="/models" class="nav-item" :class="{ active: $route.path === '/models' }" @click="closeMobileMenu">
            <el-icon><Goods /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.modelMarket') }}</span>
          </router-link>
          <router-link to="/playground" class="nav-item" :class="{ active: $route.path === '/playground' }" @click="closeMobileMenu">
            <el-icon><Monitor /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.playground') }}</span>
          </router-link>
          <router-link to="/docs" class="nav-item" :class="{ active: $route.path === '/docs' }" @click="closeMobileMenu">
            <el-icon><Document /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.apiDocs') }}</span>
          </router-link>
          <router-link to="/task-center" class="nav-item" :class="{ active: $route.path === '/task-center' }" @click="closeMobileMenu">
            <el-icon><Notebook /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.taskCenter') }}</span>
          </router-link>
          <!-- 经营分析 -->
          <div class="nav-section" v-if="!isCollapse">{{ t('nav.businessAnalysis') }}</div>
          <router-link to="/payment-admin" class="nav-item" :class="{ active: $route.path === '/payment-admin' }" @click="closeMobileMenu">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/><path d="M6 15h4"/></svg>
            <span v-if="!isCollapse">{{ t('nav.paymentAdmin') }}</span>
          </router-link>
          <router-link to="/account-ledger" class="nav-item" :class="{ active: $route.path === '/account-ledger' }" @click="closeMobileMenu">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M8 6h13"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M3 6h.01"/><path d="M3 12h.01"/><path d="M3 18h.01"/></svg>
            <span v-if="!isCollapse">{{ t('nav.accountLedger') }}</span>
          </router-link>
          <router-link to="/distribution" class="nav-item" :class="{ active: $route.path === '/distribution' }" @click="closeMobileMenu">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 12h6"/><path d="M14 6h6"/><path d="M14 18h6"/><path d="M10 12l4-6"/><path d="M10 12l4 6"/><circle cx="4" cy="12" r="2"/><circle cx="20" cy="6" r="2"/><circle cx="20" cy="18" r="2"/></svg>
            <span v-if="!isCollapse">{{ t('nav.distribution') }}</span>
          </router-link>
          <router-link to="/invite-admin" class="nav-item" :class="{ active: $route.path === '/invite-admin' }" @click="closeMobileMenu">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M19 8v6"/><path d="M22 11h-6"/></svg>
            <span v-if="!isCollapse">{{ t('nav.inviteAdmin') }}</span>
          </router-link>
          <!-- 系统管理 -->
          <div class="nav-section" v-if="!isCollapse">{{ t('nav.systemManagement') }}</div>
          <router-link to="/alerts" class="nav-item" :class="{ active: $route.path === '/alerts' }" @click="closeMobileMenu">
            <el-icon><Bell /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.alertCenter') }}</span>
            <span v-if="!isCollapse && alertCount > 0" class="alert-badge">{{ alertCount }}</span>
          </router-link>
          <router-link to="/audit" class="nav-item" :class="{ active: $route.path === '/audit' }" @click="closeMobileMenu">
            <el-icon><Memo /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.auditLog') }}</span>
          </router-link>
          <router-link to="/settings" class="nav-item" :class="{ active: $route.path === '/settings' }" @click="closeMobileMenu">
            <el-icon><Setting /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.settings') }}</span>
          </router-link>
          <router-link to="/organizations" class="nav-item" :class="{ active: $route.path === '/organizations' }" @click="closeMobileMenu">
            <el-icon><OfficeBuilding /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.organizations') }}</span>
          </router-link>
          <router-link to="/users" class="nav-item" :class="{ active: $route.path === '/users' }" @click="closeMobileMenu">
            <el-icon><User /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.users') }}</span>
          </router-link>
          <router-link to="/model-policy" class="nav-item" :class="{ active: $route.path === '/model-policy' }" @click="closeMobileMenu">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="11" width="18" height="10" rx="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>
            <span v-if="!isCollapse">{{ t('nav.modelPolicy') }}</span>
          </router-link>
          <router-link v-if="showSubscriptionNavigation" to="/subscriptions" class="nav-item" :class="{ active: $route.path === '/subscriptions' }" @click="closeMobileMenu">
            <el-icon><Collection /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.subscriptions') }}</span>
          </router-link>
        </template>

        <template v-if="userStore.isAdmin && !userStore.isSuperAdmin">
          <div class="nav-section" v-if="!isCollapse">{{ t('nav.management') }}</div>
          <router-link to="/users" class="nav-item" :class="{ active: $route.path === '/users' }" @click="closeMobileMenu">
            <el-icon><User /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.users') }}</span>
          </router-link>
          <router-link to="/model-policy" class="nav-item" :class="{ active: $route.path === '/model-policy' }" @click="closeMobileMenu">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="11" width="18" height="10" rx="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>
            <span v-if="!isCollapse">{{ t('nav.modelPolicy') }}</span>
          </router-link>
        </template>

        <template v-if="!userStore.isSuperAdmin && userStore.canAccessDistribution">
          <div class="nav-section" v-if="!isCollapse">{{ t('nav.distributionWork') }}</div>
          <router-link to="/distribution" class="nav-item" :class="{ active: $route.path === '/distribution' }" @click="closeMobileMenu">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 12h6"/><path d="M14 6h6"/><path d="M14 18h6"/><path d="M10 12l4-6"/><path d="M10 12l4 6"/><circle cx="4" cy="12" r="2"/><circle cx="20" cy="6" r="2"/><circle cx="20" cy="18" r="2"/></svg>
            <span v-if="!isCollapse">{{ distributionNavLabel }}</span>
          </router-link>
        </template>

        <template v-if="!userStore.isSuperAdmin">
          <div class="nav-section" v-if="!isCollapse">{{ t('nav.development') }}</div>
          <router-link to="/models" class="nav-item" :class="{ active: $route.path === '/models' }" @click="closeMobileMenu">
            <el-icon><Goods /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.modelMarket') }}</span>
          </router-link>
          <router-link to="/playground" class="nav-item" :class="{ active: $route.path === '/playground' }" @click="closeMobileMenu">
            <el-icon><Monitor /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.playground') }}</span>
          </router-link>
          <router-link to="/docs" class="nav-item" :class="{ active: $route.path === '/docs' }" @click="closeMobileMenu">
            <el-icon><Document /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.apiDocs') }}</span>
          </router-link>
          <router-link to="/task-center" class="nav-item" :class="{ active: $route.path === '/task-center' }" @click="closeMobileMenu">
            <el-icon><Notebook /></el-icon>
            <span v-if="!isCollapse">{{ t('nav.taskCenter') }}</span>
          </router-link>
        </template>

        <div class="nav-section" v-if="!isCollapse">{{ t('nav.usage') }}</div>
        <router-link to="/keys" class="nav-item" :class="{ active: $route.path === '/keys' }" @click="closeMobileMenu">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 11-7.778 7.778 5.5 5.5 0 017.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4"/></svg>
          <span v-if="!isCollapse">{{ t('nav.apiKeys') }}</span>
        </router-link>
        <router-link to="/usage" class="nav-item" :class="{ active: $route.path === '/usage' }" @click="closeMobileMenu">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>
          <span v-if="!isCollapse">{{ t('nav.usageStats') }}</span>
        </router-link>
        <router-link to="/usage-analytics" class="nav-item" :class="{ active: $route.path === '/usage-analytics' }" @click="closeMobileMenu">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg>
          <span v-if="!isCollapse">{{ t('nav.usageAnalytics') }}</span>
        </router-link>
        <!-- 充值中心 -->
        <router-link v-if="userStore.isExternalUser || userStore.isOrgAdmin || userStore.isSuperAdmin"
          to="/payment" class="nav-item" :class="{ active: $route.path === '/payment' }" @click="closeMobileMenu">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
          <span v-if="!isCollapse">{{ t('nav.payment') }}</span>
        </router-link>

        <!-- 订阅 -->
        <router-link v-if="showSubscriptionNavigation && (userStore.isExternalUser || userStore.isOrgAdmin || userStore.isSuperAdmin)"
          to="/my-subscription" class="nav-item" :class="{ active: $route.path === '/my-subscription' }" @click="closeMobileMenu">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20.59 13.41l-7.17 7.17a2 2 0 01-2.83 0L2 12V2h10l8.59 8.59a2 2 0 010 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>
          <span v-if="!isCollapse">{{ t('nav.mySubscription') }}</span>
        </router-link>
        <router-link v-if="userStore.canUseUserInvites" to="/my-invites" class="nav-item" :class="{ active: $route.path === '/my-invites' }" @click="closeMobileMenu">
          <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 12h6"/><path d="M14 7h6"/><path d="M14 17h6"/><path d="M10 12l4-5"/><path d="M10 12l4 5"/><circle cx="4" cy="12" r="2"/><circle cx="20" cy="7" r="2"/><circle cx="20" cy="17" r="2"/></svg>
          <span v-if="!isCollapse">{{ t('nav.myInvites') }}</span>
        </router-link>
        <router-link to="/feedback" class="nav-item" :class="{ active: $route.path === '/feedback' }" @click="closeMobileMenu">
          <el-icon><ChatDotRound /></el-icon>
          <span v-if="!isCollapse">{{ t('nav.feedbackCenter') }}</span>
          <span v-if="!isCollapse && feedbackPendingCount > 0" class="alert-badge">{{ feedbackPendingCount }}</span>
        </router-link>

      </nav>

      <!-- Balance Display (for external users: personal balance) -->
      <div v-if="!isCollapse && userStore.isExternalUser && userStore.user" class="sidebar-balance">
        <div class="balance-label">{{ t('layout.balance') }}</div>
        <div class="balance-value">&yen;{{ userStore.user.balance?.toFixed(2) || '0.00' }}</div>
      </div>
      <div v-if="!isCollapse && userStore.isSuperAdmin && userStore.user" class="sidebar-balance">
        <div class="balance-label">账户余额</div>
        <div class="balance-value">&yen;{{ (userStore.user.balance ?? 0).toFixed(2) }}</div>
      </div>
      <!-- Balance Display (for org_admin: org balance) -->
      <div v-if="!isCollapse && userStore.isOrgAdmin && userStore.user" class="sidebar-balance">
        <div class="balance-label">{{ t('layout.orgBalance') }}</div>
        <div class="balance-value">&yen;{{ (userStore.user.org_balance ?? 0).toFixed(2) }}</div>
      </div>
      <div v-if="!isCollapse && userStore.isOrgAdmin && userStore.user?.org_quota > 0" class="sidebar-balance" style="padding-top:0; border-top:none">
        <div class="balance-label">{{ t('layout.quota') }}</div>
        <div class="balance-value" style="font-size:12px">&yen;{{ userStore.user.org_quota.toFixed(2) }}</div>
      </div>

      <div class="sidebar-footer">
        <button class="collapse-btn hide-mobile" @click="isCollapse = !isCollapse">
          <el-icon><Fold v-if="!isCollapse" /><Expand v-else /></el-icon>
        </button>
      </div>
    </aside>

    <!-- Main -->
    <div class="main-area">
      <header class="top-header">
        <div class="header-left">
          <!-- Mobile hamburger -->
          <button class="hamburger-btn" @click="mobileMenuOpen = !mobileMenuOpen">
            <el-icon :size="18"><Fold v-if="mobileMenuOpen" /><Expand v-else /></el-icon>
          </button>
          <span class="page-title">{{ routePageTitle }}</span>
        </div>
        <div class="header-right">
          <!-- Org badge for org users -->
          <div v-if="userStore.user?.org_name" class="org-badge hide-mobile-sm">
            <el-icon><OfficeBuilding /></el-icon>
            {{ userStore.user.org_name }}
          </div>

          <button
            class="header-icon-btn lang-toggle"
            :title="currentLang === 'zh' ? t('lang.switchToEnglish') : t('lang.switchToChinese')"
            :aria-label="currentLang === 'zh' ? t('lang.switchToEnglish') : t('lang.switchToChinese')"
            @click="toggleLang"
          >
            <span class="lang-label">{{ currentLang === 'zh' ? 'EN' : '中' }}</span>
          </button>

          <!-- Notification Bell -->
          <el-popover placement="bottom-end" :width="340" trigger="click" @show="fetchNotifications">
            <template #reference>
              <el-badge :value="notificationCount" :hidden="notificationCount === 0" :max="99" class="notification-badge">
                <button class="header-icon-btn" :class="{ 'has-feedback': feedbackPendingCount > 0 }">
                  <el-icon :size="16"><Bell /></el-icon>
                </button>
              </el-badge>
            </template>
            <div class="notification-panel">
              <div class="notification-title">{{ t('layout.notificationCenter') }}</div>
              <div v-if="visibleNotifications.length === 0" class="notification-empty">{{ t('layout.noNotifications') }}</div>
              <div v-else class="notification-list">
                <div v-if="feedbackBellNotifications.length" class="notification-group">
                  <div class="notification-group-title">反馈消息</div>
                  <div v-for="(n, i) in feedbackBellNotifications" :key="`feedback-${i}`" class="notification-item is-feedback">
                    <el-icon :size="14" class="notification-feedback-icon">
                      <ChatDotRound />
                    </el-icon>
                    <div class="notification-content">
                      <div class="notification-item-head">
                        <div class="notification-item-title">{{ n.title }}</div>
                        <div class="notification-item-time">{{ formatNotificationTime(n.created_at) }}</div>
                      </div>
                      <div class="notification-item-msg">{{ n.message }}</div>
                    </div>
                    <button class="notification-link" @click="handleNotificationAction(n)">查看</button>
                  </div>
                </div>
                <div v-if="alertNotifications.length" class="notification-group">
                  <div class="notification-group-title">告警通知</div>
                  <div v-for="(n, i) in alertNotifications" :key="`alert-${i}`" class="notification-item is-alert">
                    <el-icon :size="14" :style="{ color: n.type === 'error' ? '#f87171' : '#fbbf24' }">
                      <CircleCloseFilled v-if="n.type === 'error'" />
                      <WarningFilled v-else />
                    </el-icon>
                    <div class="notification-content">
                      <div class="notification-item-title">{{ n.title }}</div>
                      <div class="notification-item-msg">{{ n.message }}</div>
                    </div>
                    <button v-if="n.action_path" class="notification-link" @click="handleNotificationAction(n)">处理</button>
                    <button v-else-if="n.source === 'system_notice'" class="notification-link" @click="markNotificationDone(n)">知道了</button>
                  </div>
                </div>
                <div v-if="noticeNotifications.length" class="notification-group">
                  <div class="notification-group-title">系统通知</div>
                  <div v-for="(n, i) in noticeNotifications" :key="`notice-${i}`" class="notification-item">
                    <el-icon :size="14" :style="{ color: '#60a5fa' }">
                      <InfoFilled />
                    </el-icon>
                    <div class="notification-content">
                      <div class="notification-item-title">{{ n.title }}</div>
                      <div class="notification-item-msg">{{ n.message }}</div>
                    </div>
                    <button v-if="n.action_path" class="notification-link" @click="handleNotificationAction(n)">查看</button>
                    <button v-else-if="n.source === 'system_notice'" class="notification-link" @click="markNotificationDone(n)">知道了</button>
                  </div>
                </div>
                <div v-if="!feedbackBellNotifications.length && !alertNotifications.length && !noticeNotifications.length" class="notification-empty">
                  {{ t('layout.noNotifications') }}
                </div>
              </div>
            </div>
          </el-popover>

          <!-- User dropdown -->
          <el-dropdown trigger="click" @command="handleCommand">
            <div class="user-avatar-wrap" style="cursor:pointer">
              <el-avatar :size="32" class="user-avatar">
                {{ (userStore.user?.username || '?')[0].toUpperCase() }}
              </el-avatar>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <div class="dropdown-user-info" v-if="userStore.user">
                  <div class="dropdown-avatar">{{ (userStore.user.username || '?')[0].toUpperCase() }}</div>
                  <div class="dropdown-user-text">
                    <span class="dropdown-user-name">{{ userStore.user.username }}</span>
                    <span class="dropdown-user-role">{{ roleLabel }}</span>
                  </div>
                </div>
                <el-dropdown-item command="profile">
                  <el-icon><User /></el-icon> {{ t('layout.profileSettings') }}
                </el-dropdown-item>
                <el-dropdown-item command="logout" divided style="color:#dc2626">
                  <el-icon><SwitchButton /></el-icon> {{ t('layout.logout') }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <!-- Profile Dialog -->
      <el-dialog v-model="profileVisible" :title="t('profile.title')" width="440px" destroy-on-close class="profile-dialog">
        <div class="profile-tabs">
          <button :class="['profile-tab', { active: profileTab === 'info' }]" @click="profileTab = 'info'">{{ t('profile.basicInfo') }}</button>
          <button :class="['profile-tab', { active: profileTab === 'password' }]" @click="profileTab = 'password'">{{ t('profile.changePassword') }}</button>
        </div>

        <div v-if="profileTab === 'info'" class="profile-form">
          <div class="profile-field">
            <label>{{ t('profile.username') }}</label>
            <div class="profile-readonly">{{ userStore.user?.username }}</div>
          </div>
          <div class="profile-field">
            <label>{{ t('profile.role') }}</label>
            <div class="profile-readonly">{{ roleLabel }}</div>
          </div>
          <div class="profile-field">
            <label>{{ t('profile.email') }}</label>
            <el-input v-model="profileForm.email" :placeholder="t('profile.emailPlaceholder')" />
          </div>
        </div>

        <div v-else class="profile-form">
          <div class="profile-field">
            <label>{{ t('profile.currentPassword') }}</label>
            <el-input v-model="profileForm.old_password" type="password" show-password :placeholder="t('profile.currentPasswordPlaceholder')" />
          </div>
          <div class="profile-field">
            <label>{{ t('profile.newPassword') }}</label>
            <el-input v-model="profileForm.new_password" type="password" show-password :placeholder="t('profile.newPasswordPlaceholder')" />
          </div>
          <div class="profile-field">
            <label>{{ t('profile.confirmPassword') }}</label>
            <el-input v-model="profileForm.confirm_password" type="password" show-password :placeholder="t('profile.confirmPasswordPlaceholder')" />
          </div>
        </div>

        <template #footer>
          <div class="profile-footer">
            <button class="profile-btn cancel" @click="profileVisible = false">{{ t('common.cancel') }}</button>
            <button class="profile-btn primary" @click="handleProfileSave" :disabled="profileSaving">
              {{ profileSaving ? '保存中...' : t('common.save') }}
            </button>
          </div>
        </template>
      </el-dialog>
      <main class="page-content" :class="{ 'page-content--docs': isDocsPage }">
        <!-- 余额告警横幅 -->
        <el-alert
          v-if="showGlobalBalanceWarning"
          :title="globalBalanceWarningText"
          type="warning"
          show-icon
          closable
          @close="globalAlertDismissed = true"
          style="margin-bottom:16px"
        >
          <template #default>
            <span>
              {{ globalBalanceWarningDetail }}
              <router-link v-if="userStore.isExternalUser || userStore.isOrgAdmin || userStore.isSuperAdmin" to="/payment"
                style="color:#60a5fa; font-weight:600; margin-left:8px">
                {{ t('layout.goRecharge') }}
              </router-link>
            </span>
          </template>
        </el-alert>
        <div v-if="topNotifications.length" class="top-notification-stack">
          <el-alert
            v-for="item in topNotifications"
            :key="notificationStorageKey(item)"
            :title="item.title"
            :type="item.type === 'error' ? 'error' : item.type === 'warning' ? 'warning' : 'info'"
            show-icon
            closable
            @close="dismissTopNotification(item)"
            style="margin-bottom:12px"
          >
            <template #default>
              <span>{{ item.message }}</span>
              <button v-if="item.action_path" class="top-alert-link" @click="handleNotificationAction(item)">
                {{ notificationActionLabel(item) }}
              </button>
              <button v-else-if="item.source === 'system_notice'" class="top-alert-link" @click="markNotificationDone(item)">知道了</button>
            </template>
          </el-alert>
        </div>
        <router-view v-slot="{ Component }">
          <component :is="Component" :key="$route.path" />
        </router-view>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, reactive, onMounted, onUnmounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElNotification } from 'element-plus'
import { useUserStore } from '../stores/user'
import { useThemeStore } from '../stores/theme'
import { setLanguage } from '../i18n'
import { tt } from '../i18n/runtime'
import { getAlertsStatus, updateProfile, getNotifications, markSystemNoticeRead } from '../api'
import { parseServerDateTime } from '../utils/datetime'

const { t, locale } = useI18n()
const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const themeStore = useThemeStore()
const isCollapse = ref(false)
const showSubscriptionNavigation = false
const mobileMenuOpen = ref(false)
const alertCount = ref(0)
const profileVisible = ref(false)
const profileTab = ref('info')
const profileSaving = ref(false)
const profileForm = reactive({ email: '', old_password: '', new_password: '', confirm_password: '' })
const globalAlertDismissed = ref(false)
const notifications = ref([])
const isMobile = ref(false)
const TOP_NOTIFICATION_DISMISS_KEY = 'layout.topNotificationDismissed'
const HANDLED_NOTIFICATION_KEY = 'layout.handledNotifications'
const dismissedTopNotificationKeys = ref([])
const handledNotificationKeys = ref([])
const observedNotificationKeys = new Set()
const currentLang = computed(() => locale.value)
const isDocsPage = computed(() => route.path === '/docs' || route.path === '/playground')
const routePageTitle = computed(() => {
  const titleKey = route.meta?.titleKey
  if (titleKey) return t(titleKey)
  return tt(route.meta?.title || '')
})
let notificationsBootstrapped = false
let notificationTimer = null

function handleFeedbackReadStateChanged() {
  fetchNotifications()
}

function notificationStorageNamespace() {
  return userStore.user?.id || userStore.user?.username || 'anonymous'
}

function scopedNotificationStorageKey(baseKey) {
  return `${baseKey}:${notificationStorageNamespace()}`
}

function loadDismissedTopNotificationKeys() {
  try {
    const raw = localStorage.getItem(scopedNotificationStorageKey(TOP_NOTIFICATION_DISMISS_KEY))
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function persistDismissedTopNotificationKeys() {
  localStorage.setItem(
    scopedNotificationStorageKey(TOP_NOTIFICATION_DISMISS_KEY),
    JSON.stringify(dismissedTopNotificationKeys.value)
  )
}

function loadHandledNotificationKeys() {
  try {
    const raw = localStorage.getItem(scopedNotificationStorageKey(HANDLED_NOTIFICATION_KEY))
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function persistHandledNotificationKeys() {
  localStorage.setItem(
    scopedNotificationStorageKey(HANDLED_NOTIFICATION_KEY),
    JSON.stringify(handledNotificationKeys.value)
  )
}

function reloadNotificationStateFromStorage() {
  dismissedTopNotificationKeys.value = loadDismissedTopNotificationKeys()
  handledNotificationKeys.value = loadHandledNotificationKeys()
}

function notificationStorageKey(item) {
  return [
    item?.source || 'runtime',
    item?.event_key || '',
    item?.id || '',
    item?.type || '',
    item?.title || '',
    item?.message || '',
    item?.action_path || '',
  ].join('::')
}

function dismissTopNotification(item) {
  const key = notificationStorageKey(item)
  if (!dismissedTopNotificationKeys.value.includes(key)) {
    dismissedTopNotificationKeys.value.push(key)
    persistDismissedTopNotificationKeys()
  }
}

function markNotificationHandled(item) {
  const key = notificationStorageKey(item)
  if (!handledNotificationKeys.value.includes(key)) {
    handledNotificationKeys.value.push(key)
    persistHandledNotificationKeys()
  }
}

function checkMobile() {
  isMobile.value = window.innerWidth < 768
  if (isMobile.value) {
    isCollapse.value = false
    mobileMenuOpen.value = false
  }
}

function closeMobileMenu() {
  if (isMobile.value) {
    mobileMenuOpen.value = false
  }
}

function toggleLang() {
  const newLang = currentLang.value === 'zh' ? 'en' : 'zh'
  setLanguage(newLang)
}

async function fetchNotifications() {
  try {
    const nextNotifications = await getNotifications({ suppressErrorMessage: true })
    syncIncomingNotifications(nextNotifications)
    notifications.value = nextNotifications
  } catch(e) { console.warn("Operation failed:", e) }
}

const visibleNotifications = computed(() =>
  notifications.value.filter(item => !handledNotificationKeys.value.includes(notificationStorageKey(item)))
)

function syncIncomingNotifications(items) {
  const nextKeys = items.map(notificationStorageKey)
  if (!notificationsBootstrapped) {
    nextKeys.forEach(key => observedNotificationKeys.add(key))
    notificationsBootstrapped = true
    return
  }

  items
    .filter(item => item?.source === 'feedback')
    .filter(item => !handledNotificationKeys.value.includes(notificationStorageKey(item)))
    .filter(item => {
      const key = notificationStorageKey(item)
      if (observedNotificationKeys.has(key)) return false
      observedNotificationKeys.add(key)
      return true
    })
    .slice(0, 2)
    .forEach(item => {
      ElNotification({
        title: tt(item.title || '反馈通知'),
        message: tt(item.message || ''),
        type: item.type === 'error' ? 'error' : item.type === 'warning' ? 'warning' : 'info',
        duration: 6000,
        onClick: () => {
          handleNotificationAction(item)
        },
      })
    })
}

const topNotifications = computed(() => {
  return visibleNotifications.value
    .filter(item => item?.source !== 'feedback')
    .filter(item => item?.category === 'alert')
    .filter(item => item?.title !== '余额不足')
    .filter(item => !dismissedTopNotificationKeys.value.includes(notificationStorageKey(item)))
    .sort((a, b) => {
      const score = type => (type === 'error' ? 2 : type === 'warning' ? 1 : 0)
      return score(b?.type) - score(a?.type)
    })
    .slice(0, 1)
})

const feedbackBellNotifications = computed(() =>
  visibleNotifications.value.filter(item => item?.source === 'feedback')
)
const notificationCount = computed(() => visibleNotifications.value.length)
const feedbackPendingCount = computed(() => visibleNotifications.value.filter(item => item?.source === 'feedback').length)
const alertNotifications = computed(() =>
  visibleNotifications.value.filter(item => item?.category === 'alert' && item?.source !== 'feedback')
)
const noticeNotifications = computed(() =>
  visibleNotifications.value.filter(item => item?.category !== 'alert' && item?.source !== 'feedback')
)

const showGlobalBalanceWarning = computed(() => {
  if (globalAlertDismissed.value || !userStore.user || userStore.isSuperAdmin) return false
  // 只有独立用户（无组织）才受个人余额限制；org成员走组织余额，个人余额对其无意义
  const personalLow = userStore.isExternalUser && (userStore.user.balance || 0) < 10
  const orgLow = userStore.user.org_balance !== undefined && userStore.user.org_balance !== null && userStore.user.org_balance < 50
  return personalLow || orgLow
})

const globalBalanceWarningText = computed(() => {
  if (!userStore.user) return ''
  const parts = []
  if (userStore.isExternalUser && (userStore.user.balance || 0) < 10) parts.push(t('balance.personalLow'))
  if (userStore.user.org_balance !== undefined && userStore.user.org_balance !== null && userStore.user.org_balance < 50) parts.push(t('balance.orgLow'))
  return parts.join(currentLang.value === 'zh' ? '，' : ', ')
})

const globalBalanceWarningDetail = computed(() => {
  if (!userStore.user) return ''
  const parts = []
  if (userStore.isExternalUser && (userStore.user.balance || 0) < 10) parts.push(`${t('layout.balance')} ¥${(userStore.user.balance || 0).toFixed(2)}`)
  if (userStore.user.org_balance !== undefined && userStore.user.org_balance !== null && userStore.user.org_balance < 50) parts.push(`${t('layout.orgBalance')} ¥${userStore.user.org_balance.toFixed(2)}`)
  return parts.join(currentLang.value === 'zh' ? '，' : ', ') + t('balance.rechargeHint')
})

const roleLabel = computed(() => {
  const map = { super_admin: t('role.superAdmin'), org_admin: t('role.orgAdmin'), user: t('role.user') }
  return map[userStore.user?.role] || ''
})
const distributionNavLabel = computed(() => {
  if (userStore.canViewDistributionSales && !userStore.canViewDistributionPartner) return t('nav.myPromotion')
  if (userStore.canViewDistributionPartner && !userStore.canViewDistributionSales) return t('nav.channelData')
  return t('nav.distribution')
})

let alertTimer = null
let sessionValidationInFlight = false
let lastSessionValidationAt = 0

async function validateSessionOnForeground(force = false) {
  if (!userStore.token) return
  const now = Date.now()
  if (!force && sessionValidationInFlight) return
  if (!force && now - lastSessionValidationAt < 1500) return
  sessionValidationInFlight = true
  try {
    await userStore.fetchUser({ force: true, logoutOnError: false })
    lastSessionValidationAt = Date.now()
  } catch (e) {
    // 401 会由全局拦截器统一提示并跳转，网络波动不额外打扰用户
  } finally {
    sessionValidationInFlight = false
  }
}

function handleWindowFocus() {
  void validateSessionOnForeground()
}

function handleVisibilityChange() {
  if (document.visibilityState === 'visible') {
    void validateSessionOnForeground()
  }
}

async function fetchAlertCount() {
  if (!userStore.isSuperAdmin) return
  try {
    const res = await getAlertsStatus({ suppressErrorMessage: true })
    alertCount.value = res.summary?.total || 0
  } catch(e) { console.warn("Operation failed:", e) }
}

onMounted(async () => {
  checkMobile()
  window.addEventListener('resize', checkMobile)
  window.addEventListener('focus', handleWindowFocus)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  window.addEventListener('feedback-read-state-changed', handleFeedbackReadStateChanged)
  await userStore.fetchUser()
  reloadNotificationStateFromStorage()
  await fetchNotifications()
  notificationTimer = setInterval(fetchNotifications, 20000)
  if (userStore.isSuperAdmin) {
    fetchAlertCount()
    alertTimer = setInterval(fetchAlertCount, 60000)
  }
})

onUnmounted(() => {
  clearInterval(alertTimer)
  clearInterval(notificationTimer)
  window.removeEventListener('resize', checkMobile)
  window.removeEventListener('focus', handleWindowFocus)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  window.removeEventListener('feedback-read-state-changed', handleFeedbackReadStateChanged)
})

watch(() => userStore.user?.id, () => {
  reloadNotificationStateFromStorage()
})

function handleCommand(cmd) {
  if (cmd === 'logout') {
    userStore.logout()
    router.push('/login')
  } else if (cmd === 'profile') {
    profileForm.email = userStore.user?.email || ''
    profileForm.old_password = ''
    profileForm.new_password = ''
    profileForm.confirm_password = ''
    profileTab.value = 'info'
    profileVisible.value = true
  }
}

function goNotificationTarget(path) {
  if (!path) return
  router.push(path)
}

async function markNotificationDone(item) {
  if (item?.id && item?.source === 'system_notice') {
    await markSystemNoticeRead(item.id)
  }
  markNotificationHandled(item)
  await fetchNotifications()
}

async function handleNotificationAction(item) {
  if (item?.source === 'system_notice' && item?.id) {
    await markSystemNoticeRead(item.id)
  }
  markNotificationHandled(item)
  dismissTopNotification(item)
  if (item?.action_path) goNotificationTarget(item.action_path)
  await fetchNotifications()
}

function notificationActionLabel(item) {
  const path = item?.action_path || ''
  if (path.startsWith('/feedback')) return '去反馈详情'
  if (path.startsWith('/usage')) return '去调用分析'
  if (path === '/payment') return '去充值中心'
  if (path === '/keys') return '去 API 密钥'
  if (path === '/alerts') return '去告警中心'
  return '立即处理'
}

function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || '').trim())
}

function formatNotificationTime(value) {
  if (!value || typeof value !== 'string') return ''
  const date = parseServerDateTime(value)
  if (!date) return ''
  return date.toLocaleString([], {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

async function handleProfileSave() {
  const payload = {}
  if (profileTab.value === 'info') {
    if (!profileForm.email) return ElMessage.warning(currentLang.value === 'zh' ? '请输入邮箱' : 'Please enter email')
    if (!isValidEmail(profileForm.email)) return ElMessage.warning(currentLang.value === 'zh' ? '请输入正确的邮箱地址' : 'Please enter a valid email address')
    payload.email = profileForm.email.trim()
  } else {
    if (!profileForm.old_password) return ElMessage.warning(currentLang.value === 'zh' ? '请输入当前密码' : 'Please enter current password')
    if (!profileForm.new_password) return ElMessage.warning(currentLang.value === 'zh' ? '请输入新密码' : 'Please enter new password')
    if (profileForm.new_password !== profileForm.confirm_password) return ElMessage.error(currentLang.value === 'zh' ? '两次密码不一致' : 'Passwords do not match')
    payload.old_password = profileForm.old_password
    payload.new_password = profileForm.new_password
  }
  profileSaving.value = true
  try {
    const updated = await updateProfile(payload)
    userStore.user = { ...userStore.user, ...updated }
    ElMessage.success(profileTab.value === 'info'
      ? (currentLang.value === 'zh' ? '信息已更新' : 'Profile updated')
      : (currentLang.value === 'zh' ? '密码已修改，下次登录请使用新密码' : 'Password changed successfully'))
    profileVisible.value = false
  } finally { profileSaving.value = false }
}

// keep old handleLogout for template compatibility
function handleLogout() { handleCommand('logout') }
</script>

<style scoped>
/* ============================
   Light Layout
   ============================ */
.layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
  font-family: var(--font-sans);
  background: var(--color-bg-page);
  color: var(--color-text-primary);
}

.top-notification-stack {
  margin-bottom: 16px;
}
.top-alert-link {
  margin-left: 10px;
  border: none;
  background: transparent;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.notification-group + .notification-group {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--color-border-light);
}
.notification-group-title {
  margin-bottom: 8px;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-text-muted);
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.notification-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.notification-item + .notification-item {
  margin-top: 10px;
}
.notification-item.is-alert {
  background: rgba(245, 158, 11, 0.04);
  border-radius: 10px;
  padding: 8px;
}
.notification-item.is-feedback {
  background: linear-gradient(135deg, rgba(239, 246, 255, 0.95), rgba(248, 250, 252, 0.98));
  border: 1px solid rgba(59, 130, 246, 0.12);
}
.notification-feedback-icon {
  color: #2563eb;
  margin-top: 2px;
}
.notification-content {
  flex: 1;
  min-width: 0;
}
.notification-item-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}
.notification-item-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.notification-item-time {
  flex-shrink: 0;
  font-size: 11px;
  color: var(--color-text-muted);
}
.notification-item-msg {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--color-text-secondary);
}
.notification-link {
  border: none;
  background: transparent;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  padding: 0;
}

/* ============================
   SIDEBAR — 260px / 72px collapsed
   ============================ */
.sidebar {
  width: var(--sidebar-width);
  background: #fff;
  border-right: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
  transition: width 0.2s ease;
  flex-shrink: 0;
  z-index: 100;
  overflow: hidden;
}
.sidebar.collapsed {
  width: var(--sidebar-collapsed-width);
}

/* Brand area */
.sidebar-brand {
  height: var(--header-height);
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 16px;
  flex-shrink: 0;
  overflow: hidden;
  border-bottom: 1px solid var(--color-border-light);
}
.collapsed .sidebar-brand {
  justify-content: center;
  padding: 0;
}
.brand-logo {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  overflow: hidden;
  flex-shrink: 0;
}
.brand-logo-img {
  display: block;
  width: 100%;
  height: 100%;
}
.brand-info {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.brand-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.2;
}
.brand-sub {
  font-size: 10px;
  color: var(--color-text-muted);
  white-space: nowrap;
}

/* Sidebar navigation */
.sidebar-nav {
  flex: 1;
  overflow-y: auto;
  padding: 4px 0;
}

/* Section labels */
.nav-section {
  font-size: 10px;
  font-weight: 500;
  color: var(--color-text-muted);
  letter-spacing: 0.03em;
  padding-left: 18px;
  margin-top: 14px;
  margin-bottom: 4px;
  line-height: 1;
}
.nav-section:first-child {
  margin-top: 10px;
}

/* Nav items */
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 14px;
  height: 36px;
  margin: 2px 8px;
  border-radius: 6px;
  color: var(--color-text-secondary);
  text-decoration: none;
  font-size: 13.5px;
  font-weight: 500;
  transition: all 0.12s ease;
  position: relative;
  white-space: nowrap;
  overflow: hidden;
}
.collapsed .nav-item {
  justify-content: center;
  padding: 0;
  margin: 0 8px;
}
.nav-item:hover {
  background: var(--color-bg-hover);
  color: var(--color-text-primary);
}
.nav-item.active {
  background: var(--sidebar-item-active-bg);
  color: var(--sidebar-text-active);
  font-weight: 600;
}
.nav-item.active::before {
  display: none;
}

/* Icon */
.nav-item .el-icon {
  font-size: 16px;
  flex-shrink: 0;
}
.nav-item.active .el-icon {
  color: var(--sidebar-text-active);
}
.nav-icon {
  width: 16px; height: 16px; flex-shrink: 0;
}
.nav-item.active .nav-icon {
  color: var(--sidebar-text-active);
}

/* Alert badge in nav */
.alert-badge {
  margin-left: auto;
  background: var(--accent-rose);
  color: white;
  font-size: 10px;
  font-weight: 600;
  padding: 1px 5px;
  border-radius: 8px;
  min-width: 16px;
  text-align: center;
  line-height: 1.4;
}

/* Balance display — horizontal */
.sidebar-balance {
  padding: 10px 16px;
  flex-shrink: 0;
  border-top: 1px solid var(--color-border-light);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.balance-label {
  font-size: 12px;
  color: var(--color-text-muted);
}
.balance-value {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-text-primary);
  font-family: var(--font-mono);
}

/* Sidebar footer / collapse button */
.sidebar-footer {
  padding: 6px 8px;
  flex-shrink: 0;
  border-top: 1px solid var(--color-border-light);
}
.collapse-btn {
  background: none;
  border: none;
  color: var(--color-text-muted);
  cursor: pointer;
  width: 100%;
  height: 32px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.12s ease;
}
.collapse-btn:hover {
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
}

/* ============================
   MAIN AREA
   ============================ */
.main-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
  background: var(--color-bg-page);
}

/* Header */
.top-header {
  height: var(--header-height);
  background: #fff;
  border-bottom: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  flex-shrink: 0;
  z-index: 10;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* Page title */
.page-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin: 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 6px;
}

/* Org badge */
.org-badge {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: var(--color-text-secondary);
  background: var(--color-bg-page);
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid var(--color-border);
  font-weight: 500;
  margin-right: 4px;
}

/* Header icon buttons */
.header-icon-btn {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-muted);
  cursor: pointer;
  transition: all 0.12s ease;
}
.header-icon-btn.has-feedback {
  color: #2563eb;
  background: rgba(59, 130, 246, 0.10);
  box-shadow: 0 0 0 1px rgba(59, 130, 246, 0.12);
}
.header-icon-btn.has-feedback::after {
  content: '';
  position: absolute;
  top: 6px;
  right: 6px;
  width: 6px;
  height: 6px;
  border-radius: 999px;
  background: #2563eb;
  box-shadow: 0 0 0 0 rgba(59, 130, 246, 0.28);
  animation: bell-pulse 1.6s ease-out infinite;
}
.header-icon-btn:hover {
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
}
.header-icon-btn.has-feedback:hover {
  background: rgba(59, 130, 246, 0.14);
  color: #1d4ed8;
}
.header-icon-btn.lang-toggle {
  width: auto;
  min-width: 36px;
  padding: 0 8px;
  border: 1px solid var(--color-border-light);
  background: var(--color-bg-page);
  color: var(--color-text-secondary);
}
.header-icon-btn.lang-toggle:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}

/* Language label inside button */
.lang-label {
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
}

/* User avatar */
.user-avatar-wrap {
  display: flex;
  align-items: center;
  margin-left: 4px;
}
.user-avatar {
  background: var(--sidebar-item-active-bg) !important;
  color: var(--color-primary) !important;
  font-size: 12px !important;
  font-weight: 700 !important;
  border-radius: 50% !important;
  border: 1px solid var(--color-border) !important;
}

/* Dropdown user info header */
.dropdown-user-info {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--color-border-light);
  margin-bottom: 4px;
}
.dropdown-avatar {
  width: 32px; height: 32px; border-radius: 50%;
  background: var(--sidebar-item-active-bg);
  color: var(--color-primary);
  display: flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 700; flex-shrink: 0;
}
.dropdown-user-text {
  display: flex; flex-direction: column; gap: 1px; min-width: 0;
}
.dropdown-user-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
  line-height: 1.2;
}
.dropdown-user-role {
  font-size: 11px;
  color: var(--color-text-muted);
  font-weight: 400;
}

/* Page content */
.page-content {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  background: var(--color-bg-page);
}

.page-content--docs {
  flex: 1 1 0;
  display: flex;
  flex-direction: column;
  height: 100%;
  max-height: 100%;
  min-height: 0;
  padding: 0 !important;
  overflow: hidden;
}

.page-content--docs > .docs-page-shell {
  flex: 1 1 0;
  width: 100%;
  height: 100%;
  min-height: 0;
}

.page-content--docs > .playground-outer {
  flex: 1 1 0;
  width: 100%;
  height: 100%;
  min-height: 0;
}

.page-content--docs > .page-enter-active,
.page-content--docs > .page-leave-active {
  flex: 1 1 0;
  min-height: 0;
}

.page-content--docs > .page-enter-from,
.page-content--docs > .page-leave-to {
  transform: none;
}

.page-content--docs > .top-notification-stack,
.page-content--docs > .el-alert {
  flex: 0 0 auto;
}

/* Notification panel */
.notification-badge {
  line-height: 1;
}
.notification-panel {
  max-height: 380px;
  overflow-y: auto;
  scrollbar-width: thin;
}
.notification-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
  padding-bottom: 10px;
  border-bottom: 1px solid var(--color-border-light);
  margin-bottom: 8px;
}
.notification-empty {
  text-align: center;
  color: var(--color-text-muted);
  font-size: 13px;
  padding: 24px 0;
}
.notification-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.notification-item {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 8px 10px;
  border-radius: 8px;
  transition: background 0.15s ease;
}
.notification-item:hover {
  background: var(--color-bg-hover);
}
.notification-content {
  flex: 1;
  min-width: 0;
}
.notification-item-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-primary);
  line-height: 1.4;
}
.notification-item-msg {
  font-size: 12px;
  color: var(--color-text-muted);
  margin-top: 2px;
  line-height: 1.5;
}

@keyframes bell-pulse {
  0% {
    box-shadow: 0 0 0 0 rgba(59, 130, 246, 0.28);
  }
  70% {
    box-shadow: 0 0 0 8px rgba(59, 130, 246, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(59, 130, 246, 0);
  }
}

/* Transitions */
.fade-enter-active, .fade-leave-active {
  transition: opacity 0.15s ease;
}
.fade-enter-from, .fade-leave-to {
  opacity: 0;
}

/* Page transition */
.page-enter-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}
.page-leave-active {
  transition: opacity 0.12s ease;
}
.page-enter-from {
  opacity: 0;
  transform: translateY(8px);
}
.page-leave-to {
  opacity: 0;
}

/* Hamburger menu button — hidden on desktop */
.hamburger-btn {
  display: none;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border: none;
  background: transparent;
  color: var(--color-text-primary);
  cursor: pointer;
  border-radius: 6px;
  transition: all 0.12s ease;
}
.hamburger-btn:hover {
  background: var(--color-bg-hover);
}

/* Mobile overlay */
.sidebar-overlay {
  display: none;
}

/* ============ Profile Dialog ============ */
.profile-tabs {
  display: flex; gap: 0; border-bottom: 1px solid var(--color-border); margin-bottom: 20px;
}
.profile-tab {
  padding: 8px 16px; border: none; background: none;
  font-size: 13px; font-weight: 500; color: var(--color-text-muted);
  cursor: pointer; border-bottom: 2px solid transparent;
  font-family: var(--font-sans); transition: all 0.12s;
}
.profile-tab:hover { color: var(--color-text-primary); }
.profile-tab.active {
  color: var(--color-primary); border-bottom-color: var(--color-primary); font-weight: 600;
}

.profile-form { display: flex; flex-direction: column; gap: 16px; }
.profile-field label {
  display: block; font-size: 12.5px; font-weight: 600;
  color: var(--color-text-secondary); margin-bottom: 6px;
}
.profile-readonly {
  padding: 8px 12px; border-radius: 6px;
  background: var(--color-bg-page); border: 1px solid var(--color-border-light);
  font-size: 13px; color: var(--color-text-muted);
}

.profile-footer { display: flex; justify-content: flex-end; gap: 8px; }
.profile-btn {
  padding: 7px 20px; border-radius: 6px; font-size: 13px; font-weight: 600;
  cursor: pointer; font-family: var(--font-sans); transition: all 0.12s;
}
.profile-btn.cancel {
  border: 1px solid var(--color-border); background: #fff; color: var(--color-text-secondary);
}
.profile-btn.cancel:hover { background: var(--color-bg-hover); }
.profile-btn.primary {
  border: none; background: var(--color-primary); color: #fff;
}
.profile-btn.primary:hover:not(:disabled) { opacity: 0.9; }
.profile-btn.primary:disabled { opacity: 0.4; cursor: not-allowed; }

:deep(.profile-dialog .el-dialog__header) {
  border-bottom: 1px solid var(--color-border-light); padding-bottom: 14px;
}
:deep(.profile-dialog .el-dialog__title) {
  font-size: 16px; font-weight: 700; color: var(--color-text-primary);
}
:deep(.profile-dialog .el-dialog__footer) {
  border-top: 1px solid var(--color-border-light); padding-top: 14px;
}

/* ============ Mobile Responsive ============ */
@media (max-width: 768px) {
  .sidebar {
    position: fixed;
    top: 0;
    left: 0;
    height: 100vh;
    width: 260px;
    transform: translateX(-100%);
    transition: transform 0.2s ease;
    z-index: 1001;
    box-shadow: none;
  }
  .sidebar.mobile-open {
    transform: translateX(0);
    box-shadow: 0 0 40px rgba(0, 0, 0, 0.15);
  }
  .sidebar.collapsed {
    width: 260px;
  }

  .sidebar-overlay {
    display: block;
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(0, 0, 0, 0.2);
    z-index: 1000;
    animation: fade-in 0.2s ease;
    backdrop-filter: blur(2px);
  }

  @keyframes fade-in {
    from { opacity: 0; }
    to { opacity: 1; }
  }

  .hamburger-btn {
    display: flex;
  }

  .hide-mobile {
    display: none !important;
  }

  .top-header {
    height: 56px;
    padding: 0 16px;
  }

  .page-content {
    padding: 20px 16px;
  }

  .page-content.page-content--docs {
    padding: 0;
  }
}

@media (max-width: 480px) {
  .hide-mobile-sm {
    display: none !important;
  }

  .header-right {
    gap: 2px;
  }

  .page-content {
    padding: 16px 12px;
  }

  .page-content.page-content--docs {
    padding: 0;
  }
}
</style>
