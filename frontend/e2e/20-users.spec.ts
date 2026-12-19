import { expect, test } from '@playwright/test'

import { inEnglish, openMenu, signIn, signOut } from './support.ts'

/**
 * User administration (G39): the administrator opens an account for a new clerk, who
 * signs in with the temporary password and finds the clerk's screens; the administrator
 * then deactivates the account and the clerk can no longer sign in.
 */
test('the administrator opens a clerk account, then deactivates it', async ({ page }) => {
  await signIn(page, 'admin')
  await openMenu(page, 'Users')
  await expect(page.getByRole('heading', { name: 'Users' })).toBeVisible()
  await page.getByRole('button', { name: 'New user' }).click()
  const dialog = page.getByRole('dialog', { name: 'New user' })
  await dialog.getByLabel('Full name').fill('Karani Msaidizi')
  await dialog.getByLabel('Username').fill('karani.msaidizi')
  await dialog.getByRole('checkbox', { name: /^Karani/ }).check()
  await dialog.getByRole('button', { name: 'Create user' }).click()
  const temporary = (await page.getByTestId('temporary-password').textContent()) ?? ''
  await page.getByRole('button', { name: 'Close' }).click()
  await expect(page.getByRole('heading', { name: 'Karani Msaidizi' })).toBeVisible()
  await expect(page.getByText('Must change password')).toBeVisible()
  await signOut(page)

  const fresh = 'daftari la washiriki kanisani'
  await inEnglish(page)
  await page.getByLabel('Username').fill('karani.msaidizi')
  await page.getByLabel('Password', { exact: true }).fill(temporary)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByLabel('Current password').fill(temporary)
  await page.getByLabel('New password', { exact: true }).fill(fresh)
  await page.getByLabel('Repeat the new password').fill(fresh)
  await page.getByRole('button', { name: 'Change password' }).click()
  const nav = page.getByRole('navigation', { name: 'Main menu' })
  await expect(nav.getByRole('link', { name: 'Members' })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'Users' })).toHaveCount(0)
  await signOut(page)

  await signIn(page, 'admin')
  await openMenu(page, 'Users')
  await page.getByLabel('Search by name or username').fill('karani.msaidizi')
  await page.getByRole('link', { name: 'Karani Msaidizi' }).click()
  await page.getByRole('button', { name: 'Deactivate' }).click()
  await page
    .getByRole('dialog', { name: 'Deactivate' })
    .getByRole('button', { name: 'Deactivate' })
    .click()
  await expect(page.getByText('The account is deactivated.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Reactivate' })).toBeVisible()
  await signOut(page)

  await page.getByLabel('Username').fill('karani.msaidizi')
  await page.getByLabel('Password', { exact: true }).fill(fresh)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Wrong username or password')).toBeVisible()
})
