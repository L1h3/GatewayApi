import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  deploymentPrefix,
  resolveDeploymentUrl,
  withDeploymentPrefix,
} from './deployment-url.js'

const rootLocation = {
  origin: 'https://aidemo.og.tech',
  pathname: '/',
}

const forceLocation = {
  origin: 'https://aidemo.og.tech',
  pathname: '/force/',
}

test('detects force subpath deployment from current pathname', () => {
  assert.equal(deploymentPrefix(forceLocation), '/force')
  assert.equal(deploymentPrefix(rootLocation), '')
})

test('adds force prefix to internal absolute paths only', () => {
  assert.equal(withDeploymentPrefix('/videos/result.mp4', forceLocation), '/force/videos/result.mp4')
  assert.equal(withDeploymentPrefix('/v1/responses', forceLocation), '/force/v1/responses')
  assert.equal(withDeploymentPrefix('/api/auth/me', forceLocation), '/force/api/auth/me')
  assert.equal(withDeploymentPrefix('/force/videos/result.mp4', forceLocation), '/force/videos/result.mp4')
  assert.equal(withDeploymentPrefix('/og-logo.svg', forceLocation), '/og-logo.svg')
  assert.equal(withDeploymentPrefix('https://cdn.example.com/result.mp4', forceLocation), 'https://cdn.example.com/result.mp4')
})

test('keeps root deployment URLs unchanged', () => {
  assert.equal(withDeploymentPrefix('/videos/result.mp4', rootLocation), '/videos/result.mp4')
  assert.equal(resolveDeploymentUrl('/videos/result.mp4', rootLocation), 'https://aidemo.og.tech/videos/result.mp4')
})

test('resolves force deployment URLs with origin', () => {
  assert.equal(resolveDeploymentUrl('/videos/result.mp4', forceLocation), 'https://aidemo.og.tech/force/videos/result.mp4')
  assert.equal(resolveDeploymentUrl('/v1/tasks', forceLocation), 'https://aidemo.og.tech/force/v1/tasks')
})
