import { describe, expect, it } from 'vitest'

import { parseServerTime } from './format'

describe('server times', () => {
  it('reads a time without a zone as UTC, and keeps a zone when there is one', () => {
    expect(parseServerTime('2026-12-19T20:15:00').toISOString()).toBe('2026-12-19T20:15:00.000Z')
    expect(parseServerTime('2026-12-19T20:15:00.123456').toISOString()).toBe(
      '2026-12-19T20:15:00.123Z',
    )
    expect(parseServerTime('2026-12-19T23:15:00+03:00').toISOString()).toBe(
      '2026-12-19T20:15:00.000Z',
    )
    expect(parseServerTime('2026-12-19T20:15:00Z').toISOString()).toBe('2026-12-19T20:15:00.000Z')
  })
})
