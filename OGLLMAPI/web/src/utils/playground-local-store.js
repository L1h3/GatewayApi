const DB_NAME = 'og_playground_local_artifacts'
const DB_VERSION = 1
const STORE_NAME = 'blobs'

let dbPromise = null

function openDb() {
  if (!globalThis.indexedDB) {
    return Promise.reject(new Error('当前浏览器不支持 IndexedDB 本地资源缓存'))
  }
  if (dbPromise) return dbPromise
  dbPromise = new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION)
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        const store = db.createObjectStore(STORE_NAME, { keyPath: 'key' })
        store.createIndex('session_id', 'session_id', { unique: false })
        store.createIndex('run_id', 'run_id', { unique: false })
        store.createIndex('type', 'type', { unique: false })
        store.createIndex('created_at', 'created_at', { unique: false })
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error || new Error('IndexedDB 打开失败'))
  })
  return dbPromise
}

function withStore(mode, callback) {
  return openDb().then(db => new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, mode)
    const store = tx.objectStore(STORE_NAME)
    let result
    try {
      result = callback(store)
    } catch (error) {
      reject(error)
      return
    }
    tx.oncomplete = () => resolve(result)
    tx.onerror = () => reject(tx.error || new Error('IndexedDB 操作失败'))
    tx.onabort = () => reject(tx.error || new Error('IndexedDB 操作已取消'))
  }))
}

export function createLocalArtifactKey(type, runId = '') {
  const id = globalThis.crypto?.randomUUID?.() || `${Date.now()}_${Math.random().toString(16).slice(2)}`
  return `playground:${type || 'artifact'}:${runId || 'draft'}:${id}`
}

export async function putLocalArtifactBlob({ key, blob, type, sessionId, runId, metadata = {} }) {
  if (!key || !(blob instanceof Blob)) return null
  const record = {
    key,
    blob,
    type: type || metadata.type || 'artifact',
    session_id: sessionId || metadata.session_id || '',
    run_id: runId || metadata.run_id || '',
    mime_type: blob.type || metadata.mime_type || '',
    size_bytes: blob.size || 0,
    metadata,
    created_at: Date.now(),
  }
  await withStore('readwrite', store => store.put(record))
  return record
}

export async function getLocalArtifactBlob(key) {
  if (!key) return null
  const db = await openDb()
  return await new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readonly')
    const request = tx.objectStore(STORE_NAME).get(key)
    request.onsuccess = () => resolve(request.result || null)
    request.onerror = () => reject(request.error || new Error('读取本地资源失败'))
    tx.onerror = () => reject(tx.error || new Error('读取本地资源失败'))
  })
}

export async function deleteLocalArtifactBlob(key) {
  if (!key) return false
  await withStore('readwrite', store => store.delete(key))
  return true
}

export async function listLocalArtifactsByRun(runId, type = '') {
  if (!runId) return []
  const db = await openDb()
  return await new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readonly')
    const request = tx.objectStore(STORE_NAME).index('run_id').getAll(runId)
    request.onsuccess = () => {
      const records = Array.isArray(request.result) ? request.result : []
      resolve(type ? records.filter(item => item?.type === type) : records)
    }
    request.onerror = () => reject(request.error || new Error('读取本地资源失败'))
    tx.onerror = () => reject(tx.error || new Error('读取本地资源失败'))
  })
}

function runIdFromRecord(record = {}) {
  if (record.run_id) return String(record.run_id)
  const matched = String(record.key || '').match(/^playground:video:([^:]+):/)
  return matched?.[1] || ''
}

function pickVideoRecordToKeep(records = []) {
  const sorted = [...records].sort((a, b) => Number(b?.created_at || 0) - Number(a?.created_at || 0))
  return sorted.find(record => String(record?.key || '').endsWith(':primary')) || sorted[0] || null
}

export async function compactLocalVideoArtifacts() {
  const db = await openDb()
  return await new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite')
    const store = tx.objectStore(STORE_NAME)
    const request = store.index('type').getAll('video')
    let deleted = 0

    request.onsuccess = () => {
      const groups = new Map()
      for (const record of Array.isArray(request.result) ? request.result : []) {
        const runId = runIdFromRecord(record)
        if (!runId) continue
        if (!groups.has(runId)) groups.set(runId, [])
        groups.get(runId).push(record)
      }

      for (const records of groups.values()) {
        if (records.length <= 1) continue
        const keep = pickVideoRecordToKeep(records)
        const keepKey = keep?.key || ''
        for (const record of records) {
          if (record?.key && record.key !== keepKey) {
            store.delete(record.key)
            deleted += 1
          }
        }
      }
    }
    request.onerror = () => reject(request.error || new Error('读取本地视频缓存失败'))
    tx.oncomplete = () => resolve(deleted)
    tx.onerror = () => reject(tx.error || new Error('清理本地视频缓存失败'))
    tx.onabort = () => reject(tx.error || new Error('清理本地视频缓存已取消'))
  })
}

export function blobToObjectUrl(record) {
  const blob = record?.blob instanceof Blob ? record.blob : record
  return blob instanceof Blob ? URL.createObjectURL(blob) : ''
}

export function dataUrlToBlob(dataUrl = '') {
  const [meta, data] = String(dataUrl).split(',')
  const mime = meta.match(/data:([^;]+)/)?.[1] || 'application/octet-stream'
  const binary = atob(data || '')
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i)
  return new Blob([bytes], { type: mime })
}

export function base64ToBlob(base64 = '', mime = 'application/octet-stream') {
  const binary = atob(base64)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i)
  return new Blob([bytes], { type: mime })
}

export async function fetchBlobSafely(url = '') {
  if (!url || String(url).startsWith('blob:')) return null
  const response = await fetch(url, { mode: 'cors' })
  if (!response.ok) throw new Error('远程资源读取失败')
  return await response.blob()
}

export async function estimateLocalArtifactStorage() {
  if (!navigator.storage?.estimate) return null
  try {
    return await navigator.storage.estimate()
  } catch {
    return null
  }
}
