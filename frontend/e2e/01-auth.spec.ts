import { expect, test } from '@playwright/test'

import { mainMenu, signIn, signOut, totp, inEnglish, user } from './support.ts'

test('the sign-in screen is in Kiswahili by default', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByRole('button', { name: 'Ingia' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'sw')
})

test('a wrong password is refused without saying which part was wrong', async ({ page }) => {
  await inEnglish(page)
  await page.goto('/login')
  await page.getByLabel('Username').fill(user('clerk').username)
  await page.getByLabel('Password', { exact: true }).fill('not the password at all')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Wrong username or password')).toBeVisible()
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('')
})

test('first sign-in: new password, then two-step setup, then recovery codes', async ({ page }) => {
  const u = user('newcomer')
  const fresh = 'kahawa ya asubuhi njema'
  await inEnglish(page)
  await page.goto('/login')
  await page.getByLabel('Username').fill(u.username)
  await page.getByLabel('Password', { exact: true }).fill(u.password)
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page).toHaveURL(/\/password$/)
  await page.getByLabel('Current password').fill(u.password)
  await page.getByLabel('New password', { exact: true }).fill(fresh)
  await page.getByLabel('Repeat the new password').fill(fresh)
  await page.getByRole('button', { name: 'Change password' }).click()

  // An assistant treasurer handles money, so two-step verification is required.
  await expect(page).toHaveURL(/\/mfa-setup$/)
  await expect(page.getByText('two-step verification is required')).toBeVisible()
  await expect(page.getByRole('img', { name: /QR code/ })).toBeVisible()
  const key = (await page.getByTestId('mfa-secret').textContent()) ?? ''
  await page.getByLabel('Code from the app').fill(totp(key))
  await page.getByRole('button', { name: 'Confirm' }).click()

  await expect(page.getByText('Two-step verification is on.')).toBeVisible()
  const codes = page.getByRole('list', { name: 'Save your recovery codes' })
  await expect(codes.getByRole('listitem')).toHaveCount(10)
  await page.getByLabel('I have saved my recovery codes somewhere safe.').check()
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('navigation', { name: 'Main menu' })).toBeVisible()

  // Next time the code is asked for.
  await signOut(page)
  await page.getByLabel('Username').fill(u.username)
  await page.getByLabel('Password', { exact: true }).fill(fresh)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByLabel('Verification code').fill(totp(key))
  await page.getByRole('button', { name: 'Verify' }).click()
  await expect(page.getByRole('navigation', { name: 'Main menu' })).toBeVisible()
})

test('each role sees only its own menu', async ({ page }) => {
  await signIn(page, 'clerk')
  let menu = await mainMenu(page)
  await expect(menu.getByRole('link', { name: 'Members' })).toBeVisible()
  await expect(menu.getByRole('link', { name: 'Weekly receipts' })).toHaveCount(0)
  await expect(menu.getByRole('link', { name: /Monthly report/ })).toHaveCount(0)
  await expect(menu.getByRole('link', { name: 'Conference remittances' })).toHaveCount(0)
  await signOut(page)

  await signIn(page, 'treasurer')
  menu = await mainMenu(page)
  await expect(menu.getByRole('link', { name: 'Weekly receipts' })).toBeVisible()
  await expect(menu.getByRole('link', { name: 'Bank deposits' })).toBeVisible()
  await expect(menu.getByRole('link', { name: /Monthly report/ })).toBeVisible()
  await expect(menu.getByRole('link', { name: 'Conference remittances' })).toBeVisible()
})
