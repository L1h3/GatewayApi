import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import {
  clearServiceStatus,
  recordServiceFailure,
  recordServiceSuccess,
  serviceStatusState,
} from './service-status.js'

beforeEach(() => {
  clearServiceStatus()
})

test('ordinary 503 responses do not show the server repair page', () => {
  const failure = {
    response: {
      status: 503,
      data: { error: { message: 'All channels failed', code: '503' } },
    },
  }

  assert.equal(recordServiceFailure(failure), false)
  assert.equal(serviceStatusState.active, false)

  assert.equal(recordServiceFailure(failure), false)
  assert.equal(serviceStatusState.active, false)

  assert.equal(recordServiceFailure(failure), false)
  assert.equal(serviceStatusState.active, false)
  assert.equal(serviceStatusState.failures, 0)
})

test('network failures do not show the server repair page', () => {
  const failure = new Error('Network Error')

  assert.equal(recordServiceFailure(failure), false)
  assert.equal(recordServiceFailure(failure), false)
  assert.equal(recordServiceFailure(failure), false)
  assert.equal(serviceStatusState.active, false)
  assert.equal(serviceStatusState.failures, 0)
})

test('transient 5xx responses leave normal request handling in place', () => {
  const failure = {
    response: {
      status: 502,
      data: { error: { message: 'Bad Gateway' } },
    },
  }

  recordServiceFailure(failure)
  recordServiceFailure(failure)
  assert.equal(recordServiceFailure(failure), false)
  assert.equal(serviceStatusState.active, false)

  recordServiceSuccess()
  assert.equal(serviceStatusState.active, false)
  assert.equal(serviceStatusState.failures, 0)
})

test('maintenance 503 responses activate the service status immediately', () => {
  const failure = {
    response: {
      status: 503,
      headers: { 'x-service-status': 'maintenance' },
      data: { error: { message: '系统维护中，请稍后重试', code: 'MAINTENANCE_MODE' } },
    },
  }

  assert.equal(recordServiceFailure(failure), true)
  assert.equal(serviceStatusState.active, true)
  assert.equal(serviceStatusState.kind, 'maintenance')
  assert.equal(serviceStatusState.statusCode, 503)
  assert.equal(serviceStatusState.failures, 1)
})

test('maintenance page is not cleared by unrelated successful responses', () => {
  const failure = {
    response: {
      status: 503,
      headers: { 'x-service-status': 'maintenance' },
      data: { error: { message: '系统维护中，请稍后重试', code: 'MAINTENANCE_MODE' } },
    },
  }

  recordServiceFailure(failure)
  recordServiceSuccess()
  assert.equal(serviceStatusState.active, true)
  assert.equal(serviceStatusState.kind, 'maintenance')
})
