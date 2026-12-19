import { describe, expect, it } from 'vitest'

import {
  clearDrafts,
  DRAFT_DAYS,
  draftKey,
  fingerprint,
  pruneDrafts,
  readDraft,
  writeDraft,
} from './drafts'

const DAY = 24 * 60 * 60_000
const NOW = Date.parse('2026-12-19T10:00:00Z')

describe('drafts kept on this device', () => {
  it('keeps a draft with its base and reads it back', () => {
    const key = draftKey(1, 'batch.5')
    expect(writeDraft(key, 'b1', [{ a: 1 }], NOW)).toBe(true)
    expect(readDraft(key, NOW + DAY)).toEqual({
      savedAt: '2026-12-19T10:00:00.000Z',
      base: 'b1',
      data: [{ a: 1 }],
    })
  })

  it('drops expired and damaged drafts', () => {
    const old = draftKey(1, 'batch.5')
    writeDraft(old, 'b1', [], NOW)
    expect(readDraft(old, NOW + (DRAFT_DAYS + 1) * DAY)).toBeNull()
    expect(localStorage.getItem(old)).toBeNull()

    const damaged = draftKey(1, 'batch.6')
    localStorage.setItem(damaged, '{not json')
    expect(readDraft(damaged)).toBeNull()
    expect(localStorage.getItem(damaged)).toBeNull()
  })

  it('clears one user’s drafts and prunes expired ones of anyone', () => {
    writeDraft(draftKey(1, 'batch.5'), 'b', [], NOW)
    writeDraft(draftKey(12, 'batch.5'), 'b', [], NOW)
    writeDraft(draftKey(2, 'batch.5'), 'b', [], NOW - (DRAFT_DAYS + 1) * DAY)
    localStorage.setItem('cfm.language', 'sw')
    clearDrafts(1)
    expect(localStorage.getItem(draftKey(1, 'batch.5'))).toBeNull()
    expect(localStorage.getItem(draftKey(12, 'batch.5'))).not.toBeNull() // not user 1's
    pruneDrafts(NOW)
    expect(localStorage.getItem(draftKey(2, 'batch.5'))).toBeNull()
    expect(localStorage.getItem(draftKey(12, 'batch.5'))).not.toBeNull()
    expect(localStorage.getItem('cfm.language')).toBe('sw') // not a draft
  })

  it('fingerprints values by content', () => {
    expect(fingerprint([{ id: 1, lines: { '2': '10.00' } }])).toBe(
      fingerprint([{ id: 1, lines: { '2': '10.00' } }]),
    )
    expect(fingerprint([{ id: 1 }])).not.toBe(fingerprint([{ id: 2 }]))
  })
})
