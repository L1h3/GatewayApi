import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { getMe } from '../api'

export const useUserStore = defineStore('user', () => {
  const user = ref(null)
  const token = ref(localStorage.getItem('token') || '')
  let refreshPromise = null
  let lastRefreshAt = 0

  const isSuperAdmin = computed(() => user.value?.role === 'super_admin')
  const isOrgAdmin = computed(() => user.value?.role === 'org_admin')
  const isAdmin = computed(() => isSuperAdmin.value || isOrgAdmin.value)
  const hasOrg = computed(() => !!user.value?.org_id)
  const isExternalUser = computed(() => user.value?.role === 'user' && !user.value?.org_id)
  const canUseUserInvites = computed(() => user.value?.role === 'user')
  const canCreateKey = computed(() => user.value?.can_create_key !== false)
  const distributionPermissions = computed(() => user.value?.distribution_permissions || {})
  const distributionRoles = computed(() => user.value?.distribution_roles || [])
  const canAccessDistribution = computed(() => isSuperAdmin.value || Boolean(distributionPermissions.value.can_access_distribution))
  const canViewDistributionSales = computed(() => isSuperAdmin.value || Boolean(distributionPermissions.value.can_view_sales))
  const canViewDistributionPartner = computed(() => isSuperAdmin.value || Boolean(distributionPermissions.value.can_view_partner))
  const canViewDistributionSettlements = computed(() => isSuperAdmin.value || Boolean(distributionPermissions.value.can_view_settlements))
  const canManageDistribution = computed(() => Boolean(
    isSuperAdmin.value
    || distributionPermissions.value.can_manage_sources
    || distributionPermissions.value.can_manage_attributions
    || distributionPermissions.value.can_manage_settlements
  ))
  const canManageDistributionRoles = computed(() => isSuperAdmin.value || Boolean(distributionPermissions.value.can_manage_distribution_roles))

  function setToken(t) {
    token.value = t
    localStorage.setItem('token', t)
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem('token')
  }

  async function fetchUser(options = {}) {
    const { logoutOnError = true, force = false } = options
    if (!token.value) return
    const now = Date.now()
    if (!force && refreshPromise) return refreshPromise
    if (!force && user.value && now - lastRefreshAt < 1200) return user.value

    refreshPromise = (async () => {
      try {
        user.value = await getMe()
        lastRefreshAt = Date.now()
        return user.value
      } catch (e) {
        if (logoutOnError) logout()
        throw e
      } finally {
        refreshPromise = null
      }
    })()

    try {
      return await refreshPromise
    } catch (e) {
      if (!logoutOnError) return user.value
      throw e
    }
  }

  async function refreshBalance(force = false) {
    return fetchUser({ logoutOnError: false, force })
  }

  return {
    user,
    token,
    isSuperAdmin,
    isOrgAdmin,
    isAdmin,
    hasOrg,
    isExternalUser,
    canUseUserInvites,
    canCreateKey,
    distributionPermissions,
    distributionRoles,
    canAccessDistribution,
    canViewDistributionSales,
    canViewDistributionPartner,
    canViewDistributionSettlements,
    canManageDistribution,
    canManageDistributionRoles,
    setToken,
    logout,
    fetchUser,
    refreshBalance,
  }
})
