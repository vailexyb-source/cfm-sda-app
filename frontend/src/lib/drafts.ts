// Unsaved work kept on this device (gap G25): a power or network cut must not lose the
// receipt rows typed since the last save. Drafts are kept per user in localStorage, with
// a fingerprint of the server's rows they were typed on ("base"), and expire after
// DRAFT_DAYS: they hold giver names and amounts, which are confidential (Security §5).
// A deliberate sign-out removes the user's drafts.

const PREFIX = 'cfm.draft.'
export const DRAFT_DAYS = 3
const DAY_MS = 24 * 60 * 60_000

export interface StoredDraft<T> {
  savedAt: string
  base: string
  data: T
}

export function draftKey(userId: number, name: string): string {
  return `${PREFIX}${userId}.${name}`
}

function expired(savedAt: string, now: number): boolean {
  const at = Date.parse(savedAt)
  return Number.isNaN(at) || now - at > DRAFT_DAYS * DAY_MS
}

/** The draft kept under `key`, or null (none, unreadable or expired: then removed). */
export function readDraft<T>(key: string, now = Date.now()): StoredDraft<T> | null {
  let raw: string | null
  try {
    raw = localStorage.getItem(key)
  } catch {
    return null // storage blocked (private mode, policy)
  }
  if (raw === null) return null
  try {
    const stored = JSON.parse(raw) as StoredDraft<T>
    if (typeof stored.base === 'string' && !expired(stored.savedAt, now)) return stored
  } catch {
    // fall through: a damaged entry is dropped
  }
  removeDraft(key)
  return null
}

/** Keeps the draft; false when the device refused (storage full or blocked). */
export function writeDraft<T>(key: string, base: string, data: T, now = Date.now()): boolean {
  const stored: StoredDraft<T> = { savedAt: new Date(now).toISOString(), base, data }
  try {
    localStorage.setItem(key, JSON.stringify(stored))
    return true
  } catch {
    return false
  }
}

export function removeDraft(key: string): void {
  try {
    localStorage.removeItem(key)
  } catch {
    // storage blocked: nothing was kept either
  }
}

function draftKeys(): string[] {
  try {
    return Object.keys(localStorage).filter((k) => k.startsWith(PREFIX))
  } catch {
    return []
  }
}

/** Removes one user's drafts (a deliberate sign-out). */
export function clearDrafts(userId: number): void {
  for (const key of draftKeys()) {
    if (key.startsWith(`${PREFIX}${userId}.`)) removeDraft(key)
  }
}

/** Removes every expired draft on this device, whoever typed it. */
export function pruneDrafts(now = Date.now()): void {
  for (const key of draftKeys()) readDraft(key, now)
}

/** A short, stable fingerprint of a value (djb2 over its JSON): has the base changed? */
export function fingerprint(value: unknown): string {
  const text = JSON.stringify(value) ?? ''
  let hash = 5381
  for (let i = 0; i < text.length; i++) hash = ((hash << 5) + hash + text.charCodeAt(i)) | 0
  return `${text.length}:${(hash >>> 0).toString(36)}`
}
