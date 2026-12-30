import { parseServerDateTime } from './datetime.js'

export function normalizeSearchText(value) {
  return String(value ?? '').trim().toLowerCase()
}

export function compactSearchText(value) {
  return normalizeSearchText(value).replace(/[^\p{L}\p{N}]+/gu, '')
}

export function rowCreatedDateKey(value) {
  const date = parseServerDateTime(value)
  if (!date) return ''
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function userMatchesSearch(row, query) {
  const normalizedQuery = normalizeSearchText(query)
  if (!normalizedQuery) return true
  const compactQuery = compactSearchText(normalizedQuery)
  const values = [
    row?.username,
    row?.email,
  ]
  const haystack = values.map(normalizeSearchText).join(' ')
  if (haystack.includes(normalizedQuery)) return true
  if (!compactQuery) return false
  return values.map(compactSearchText).some(value => value.includes(compactQuery))
}
