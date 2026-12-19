import { expect, test } from '@playwright/test'

import { inEnglish, openMenu, signIn, signOut } from './support.ts'

/**
 * A member sees their own giving (BRS §8.3 Q3). The administrator opens an account for
 * Neema Mwakalinga from the profile; Neema signs in with the temporary password, chooses
 * a new one, and finds what spec 02 posted (65,000) under "My giving", and nothing
 * else of the church's.
 */
test('the administrator opens an account and the member sees their own giving', async ({
  page,
}) => {
  await signIn(page, 'admin')
  await openMenu(page, 'Members')
  await page.getByRole('link', { name: /Neema Mwakalinga/ }).click()
  await page.getByRole('button', { name: 'Open an account for the member' }).click()
  const dialog = page.getByRole('dialog', { name: 'Open an account for the member' })
  await expect(dialog.getByLabel('Username')).toHaveValue('neema.mwakalinga')
  await dialog.getByRole('button', { name: 'Open account' }).click()
  const temporary = (await page.getByTestId('temporary-password').textContent()) ?? ''
  expect(temporary.length).toBeGreaterThan(8)
  await page.getByRole('button', { name: 'Close' }).click()
  await expect(page.getByText('Sees their own giving')).toBeVisible()
  await signOut(page)

  const fresh = 'mvua ya masika imefika'
  await inEnglish(page)
  await page.getByLabel('Username').fill('neema.mwakalinga')
  await page.getByLabel('Password', { exact: true }).fill(temporary)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/password$/)
  await page.getByLabel('Current password').fill(temporary)
  await page.getByLabel('New password', { exact: true }).fill(fresh)
  await page.getByLabel('Repeat the new password').fill(fresh)
  await page.getByRole('button', { name: 'Change password' }).click()

  const nav = page.getByRole('navigation', { name: 'Main menu' })
  await expect(nav).toBeVisible()
  await expect(nav.getByRole('link', { name: 'Members' })).toHaveCount(0)
  await openMenu(page, 'My giving')
  await expect(page.getByRole('heading', { name: 'My giving' })).toBeVisible()
  // This year by default; start a year earlier so a run in early January still sees it.
  await page.getByLabel('From').fill(`${new Date().getFullYear() - 1}-01-01`)
  const summary = page.getByRole('region', { name: 'MUHTASARI KWA AINA YA MCHANGO' })
  await expect(summary.getByRole('row').last()).toContainText('65,000.00')
})
