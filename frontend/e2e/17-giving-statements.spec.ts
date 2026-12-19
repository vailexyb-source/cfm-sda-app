import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * Giving statements (BR-RPT-06) read what spec 02 posted: Neema Mwakalinga gave Tithe
 * 50,000, Combined Offering 10,000 and Building 5,000 on the last Sabbath. Only those who
 * may see individual giving (here the treasurer) find the statement; the clerk does not.
 */
test('the treasurer opens a member giving statement from the profile', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Members')
  await page.getByRole('link', { name: /Neema Mwakalinga/ }).click()
  await page.getByRole('link', { name: 'Giving statement', exact: true }).click()

  await expect(page.getByRole('heading', { name: 'Giving statement' })).toBeVisible()
  // This year by default; start a year earlier so a run in early January still sees it.
  await page.getByLabel('From').fill(`${new Date().getFullYear() - 1}-01-01`)
  await expect(page.getByText('CONFIDENTIAL', { exact: true })).toBeVisible()
  const summary = page.getByRole('region', { name: 'MUHTASARI KWA AINA YA MCHANGO' })
  await expect(summary.getByRole('row').last()).toContainText('65,000.00')
  await expect(page.getByRole('button', { name: /Excel/ })).toBeEnabled()
})

test('the clerk sees no giving statement', async ({ page }) => {
  await signIn(page, 'clerk')
  await openMenu(page, 'Members')
  await page.getByRole('link', { name: /Neema Mwakalinga/ }).click()
  await expect(page.getByRole('heading', { name: 'Neema Mwakalinga' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Giving statement', exact: true })).toHaveCount(0)
})
