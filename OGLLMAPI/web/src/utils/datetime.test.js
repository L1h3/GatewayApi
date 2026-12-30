import { test } from 'node:test'
import assert from 'node:assert/strict'
import { parseServerDateTime } from './datetime.js'

test('timezone-less server datetimes are parsed as local wall-clock time', () => {
  const value = '2026-05-01T18:20:00'
  assert.equal(parseServerDateTime(value)?.getTime(), new Date(value).getTime())
})

test('explicit timezone offsets are preserved', () => {
  const value = '2026-05-01T18:20:00+08:00'
  assert.equal(parseServerDateTime(value)?.getTime(), new Date(value).getTime())
})

test('space-separated datetimes remain supported', () => {
  assert.equal(
    parseServerDateTime('2026-05-01 18:20:00')?.getTime(),
    new Date('2026-05-01T18:20:00').getTime(),
  )
})
