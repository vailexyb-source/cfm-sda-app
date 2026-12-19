import { expect, test } from '@playwright/test'

import { lastSabbath, openMenu, signIn } from './support.ts'

/**
 * Rows typed but not saved survive a reload (G25): the page comes back from the refresh
 * cookie with the rows in the grid, and they are forgotten once the grid is saved. A
 * Special batch, so it does not clash with spec 02's Sabbath batch.
 */
test('unsaved receipt rows come back after the page is reloaded', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Weekly receipts')
  await page.getByRole('button', { name: 'New batch' }).click()
  const dialog = page.getByRole('dialog', { name: 'New batch' })
  await dialog.getByLabel('Week-ending date').fill(lastSabbath())
  await dialog.getByLabel('Type', { exact: true }).selectOption({ label: 'Special' })
  await dialog.getByRole('button', { name: 'Continue' }).click()
  await expect(page).toHaveURL(/\/receipts\/\d+$/)

  await page.getByLabel('Giver type, row 1').selectOption({ label: 'Visitor' })
  await page.getByLabel('Giver, row 1').fill('Mgeni Rehema')
  await page.getByLabel('Combined Offering, row 1').fill('3500')
  await expect(page.getByText('There are unsaved changes.')).toBeVisible()

  await page.reload()
  await expect(page.getByText(/1 unsaved row typed on this device/)).toBeVisible()
  await expect(page.getByLabel('Giver, row 1')).toHaveValue('Mgeni Rehema')
  await expect(page.getByLabel('Combined Offering, row 1')).toHaveValue('3500')

  await page.getByRole('button', { name: 'Save grid' }).click()
  await expect(page.getByText('Saved.')).toBeVisible()
  await expect(page.getByTestId('batch-total')).toHaveText('3,500.00')
  await page.reload()
  await expect(page.getByLabel('Receipt number, row 1')).toHaveValue(/^A-\d{6}$/)
  await expect(page.getByText(/unsaved row typed on this device/)).toHaveCount(0)
})
