import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * Opening balances (G10) are one set for the whole church and would change every balance
 * the other specs check, so this spec opens the screen and checks it without saving.
 */
test('the treasurer opens the opening balances with every fund listed', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Opening balances')
  await expect(page.getByRole('heading', { name: 'Opening balances' })).toBeVisible()
  const local = page.getByRole('region', { name: 'Local church funds' })
  await expect(local.getByRole('textbox', { name: 'Mnacho' })).toBeVisible()
  const conference = page.getByRole('region', { name: 'Conference funds (trust)' })
  await expect(conference.getByRole('textbox', { name: /Tithe/ })).toBeVisible()
  await expect(page.getByLabel('Balances as at the end of')).toBeVisible()
})
