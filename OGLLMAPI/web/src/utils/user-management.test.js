import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

import { canEditUserRow, canManageUserRow } from './user-permissions.js'
import { userMatchesSearch } from './user-search.js'

const view = name => readFile(new URL(`../views/${name}`, import.meta.url), 'utf8')

test('用户管理搜索只按用户身份信息匹配，列表展示密钥配置状态', async () => {
  const source = await view('Users.vue')
  const row = {
    username: 'orgadmin',
    email: 'orgadmin@example.com',
    role: 'org_admin',
    usage_total_tokens: 889,
  }

  assert.equal(userMatchesSearch(row, 'orgadmin'), true)
  assert.equal(userMatchesSearch(row, 'example.com'), true)
  assert.equal(userMatchesSearch(row, '组织管理员'), false)
  assert.equal(userMatchesSearch(row, '889'), false)
  assert.match(source, /tr\('搜索用户', 'Search users'\)/)
  assert.match(source, /tr\('日期', 'Date'\)/)
  assert.doesNotMatch(source, /搜索用户、角色/)
  assert.doesNotMatch(source, /Token 用量', 'Search users/)
  assert.doesNotMatch(source, /Token 用量/)
  assert.doesNotMatch(source, /Token Usage/)
  assert.match(source, /密钥状态/)
  assert.match(source, /Key Status/)
  assert.match(source, /keyStatusLabel/)
  assert.match(source, /has_active_key/)
  assert.match(source, /userRoleLabel/)
  assert.match(source, /roleOrgLabel/)
  assert.match(source, /roleOrgMissing/)
  assert.match(source, /roleDistributionLabel/)
  assert.match(source, /组织用户/)
  assert.match(source, /独立用户/)
  assert.match(source, /未分配组织/)
  assert.match(source, /分销：/)
  assert.match(source, /needsKeyStatusFallback/)
  assert.match(source, /create_api_key/)
  assert.match(source, /同时创建 API 密钥/)
  assert.match(source, /新用户 API 密钥/)
  assert.match(source, /created_api_key/)
  assert.match(source, /密钥明文只在本次创建后展示/)
  assert.doesNotMatch(source, /usageCellTitle/)
  assert.doesNotMatch(source, /创建日期', 'Create Date'/)
  assert.match(source, /\.users-table\.is-super-admin \.col-user \{ width: 22%; \}/)
  assert.match(source, /\.users-table\.is-super-admin \.col-role \{ width: 14%; \}/)
  assert.match(source, /\.users-table\.is-super-admin \.col-key \{ width: 10%; \}/)
  assert.match(source, /\.users-table\.is-super-admin \.col-created \{ width: 17%; \}/)
  assert.match(source, /\.users-table\.is-super-admin \.col-actions \{ width: 20%; \}/)
  assert.match(source, /\.users-table thead th,\n\.users-table thead th\.center,\n\.users-table thead th\.right/)
  assert.match(source, /height: 52px;/)
  assert.match(source, /text-align: center;/)
  assert.match(source, /vertical-align: middle;/)
  assert.match(source, /\.users-table tbody td,\n\.users-table tbody td\.center,\n\.users-table tbody td\.right/)
  assert.match(source, /\.user-cell \{[\s\S]*?justify-content: center;/)
  assert.match(source, /\.user-main \{[\s\S]*?text-align: center;/)
  assert.match(source, /max-width: 100%;/)
  assert.doesNotMatch(source, /user-avatar/)
  assert.doesNotMatch(source, /rowIndex/)
  assert.match(source, /\.role-cell \{[\s\S]*?align-items: center;[\s\S]*?text-align: center;/)
  assert.match(source, /\.action-group \{[\s\S]*?display: flex;[\s\S]*?flex-wrap: wrap;[\s\S]*?justify-content: center;/)
  assert.match(source, /\.users-table\.is-org-admin \.col-user \{ width: 22%; \}/)
  assert.match(source, /\.users-table\.is-org-admin \.col-role \{ width: 17%; \}/)
  assert.match(source, /\.users-table\.is-org-admin \.col-actions \{ width: 22%; \}/)
  assert.doesNotMatch(source, /<col class="col-org"/)
  assert.doesNotMatch(source, /<col class="col-dist-role"/)
  assert.doesNotMatch(source, /<th[^>]*>\{\{\s*tr\('分销身份', 'Distribution Role'\)\s*\}\}<\/th>/)
  assert.doesNotMatch(source, /distribution-role-tag/)
  assert.match(source, /\.user-main \.cell-name/)
  assert.doesNotMatch(source, /col-user \{ width: 38%/)
})

test('组织管理员列表中的组织管理员账号显示同样的编辑启停删除动作', () => {
  const current = { id: 'org-admin-1', role: 'org_admin', org_id: 'org-a' }
  const selfRow = { id: 'org-admin-1', role: 'org_admin', org_id: 'org-a' }
  const peerAdmin = { id: 'org-admin-2', role: 'org_admin', org_id: 'org-a' }
  const otherOrgAdmin = { id: 'org-admin-3', role: 'org_admin', org_id: 'org-b' }
  const superAdmin = { id: 'super-admin-1', role: 'super_admin', org_id: '' }

  assert.equal(canEditUserRow(selfRow, current, false), true)
  assert.equal(canManageUserRow(selfRow, current, false), true)
  assert.equal(canEditUserRow(peerAdmin, current, false), true)
  assert.equal(canManageUserRow(peerAdmin, current, false), true)
  assert.equal(canManageUserRow(otherOrgAdmin, current, false), false)
  assert.equal(canManageUserRow(superAdmin, current, false), false)
})
