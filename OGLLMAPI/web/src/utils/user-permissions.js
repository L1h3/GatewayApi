function isSameOrganization(row, currentUser) {
  if (!currentUser?.org_id) return row?.id === currentUser?.id
  return row?.org_id === currentUser.org_id
}

function isOrgManageableRole(row) {
  return row?.role === 'user' || row?.role === 'org_admin'
}

export function canEditUserRow(row, currentUser, isSuperAdmin = false) {
  if (isSuperAdmin) return true
  return isSameOrganization(row, currentUser) && isOrgManageableRole(row)
}

export function canManageUserRow(row, currentUser, isSuperAdmin = false) {
  if (isSuperAdmin) return row?.id !== currentUser?.id
  return isSameOrganization(row, currentUser) && isOrgManageableRole(row)
}
