import { createHmac } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { expect, type Page } from '@playwright/test'

export const USERS_FILE = fileURLToPath(new URL('./.state/users.json', import.meta.url))

export type UserKey =
  'admin' | 'treasurer' | 'pastor' | 'clerk' | 'deacon' | 'elder' | 'leader' | 'newcomer'

export interface E2EUser {
  username: string
  password: string
  full_name: string
  mfa_secret: string | null
}

export function user(key: UserKey): E2EUser {
  const all = JSON.parse(readFileSync(USERS_FILE, 'utf-8')) as Record<UserKey, E2EUser>
  return all[key]
}

function base32(secret: string): Buffer {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
  let bits = ''
  for (const ch of secret.replace(/[\s=]/g, '').toUpperCase()) {
    const value = alphabet.indexOf(ch)
    if (value < 0) throw new Error(`not base32: ${ch}`)
    bits += value.toString(2).padStart(5, '0')
  }
  const bytes = []
  for (let i = 0; i + 8 <= bits.length; i += 8) bytes.push(parseInt(bits.slice(i, i + 8), 2))
  return Buffer.from(bytes)
}

/** RFC 6238 code (SHA-1, 6 digits, 30 s), as an authenticator app shows it. */
export function totp(secret: string, at = Date.now()): string {
  const counter = Buffer.alloc(8)
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 1000 / 30)))
  const hmac = createHmac('sha1', base32(secret)).update(counter).digest()
  const offset = hmac[hmac.length - 1] & 0xf
  const code = (hmac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000
  return code.toString().padStart(6, '0')
}

/** Screens in English for readable selectors; one test checks the Kiswahili default. */
export async function inEnglish(page: Page) {
  await page.addInitScript(() => localStorage.setItem('cfm.language', 'en'))
}

export async function signIn(page: Page, key: UserKey) {
  const u = user(key)
  await inEnglish(page)
  await page.goto('/login')
  await page.getByLabel('Username').fill(u.username)
  await page.getByLabel('Password', { exact: true }).fill(u.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  if (u.mfa_secret) {
    await page.getByLabel('Verification code').fill(totp(u.mfa_secret))
    await page.getByRole('button', { name: 'Verify' }).click()
  }
  await expect(page.getByRole('navigation', { name: 'Main menu' })).toBeVisible()
}

export async function signOut(page: Page) {
  await page.getByRole('button', { name: /^My account:/ }).click()
  await page.getByRole('button', { name: 'Sign out', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
}

/** The main menu with every group opened, so each link the user may use is in view. */
export async function mainMenu(page: Page) {
  const nav = page.getByRole('navigation', { name: 'Main menu' })
  await expect(nav).toBeVisible()
  const closed = nav.getByRole('button', { expanded: false })
  while ((await closed.count()) > 0) await closed.first().click()
  return nav
}

/** Navigates with the main menu, as a user would. */
export async function openMenu(page: Page, name: string) {
  const nav = await mainMenu(page)
  await nav.getByRole('link', { name }).click()
}

/** The Saturday on or before today (in Tanzania), as yyyy-mm-dd. */
export function lastSabbath(): string {
  const today = new Date(new Date().toLocaleString('en-US', { timeZone: 'Africa/Dar_es_Salaam' }))
  const back = (today.getDay() + 1) % 7 // Saturday is 6
  today.setDate(today.getDate() - back)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`
}

/** dd/mm/yyyy, as the screens show dates. */
export function shown(iso: string): string {
  const [y, m, d] = iso.split('-')
  return `${d}/${m}/${y}`
}
