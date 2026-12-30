const MODEL_MARKET_SYNC_EVENT = 'model-market-status-changed'
const MODEL_MARKET_SYNC_KEY = 'modelMarket.statusChanged'

function normalizePayload(detail = {}) {
  return {
    at: Date.now(),
    ...detail,
  }
}

export function emitModelMarketStatusChanged(detail = {}) {
  const payload = normalizePayload(detail)

  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(MODEL_MARKET_SYNC_EVENT, { detail: payload }))
  }

  try {
    localStorage.setItem(MODEL_MARKET_SYNC_KEY, JSON.stringify(payload))
  } catch (error) {
    console.warn('model market sync write failed:', error)
  }

  return payload
}

export function subscribeModelMarketStatusChanged(callback) {
  if (typeof window === 'undefined') return () => {}

  const emit = payload => {
    try {
      callback(payload)
    } catch (error) {
      console.warn('model market sync callback failed:', error)
    }
  }

  const handleCustomEvent = event => emit(event?.detail || null)
  const handleStorage = event => {
    if (event.key !== MODEL_MARKET_SYNC_KEY || !event.newValue) return
    try {
      emit(JSON.parse(event.newValue))
    } catch {
      emit(null)
    }
  }

  window.addEventListener(MODEL_MARKET_SYNC_EVENT, handleCustomEvent)
  window.addEventListener('storage', handleStorage)

  return () => {
    window.removeEventListener(MODEL_MARKET_SYNC_EVENT, handleCustomEvent)
    window.removeEventListener('storage', handleStorage)
  }
}
