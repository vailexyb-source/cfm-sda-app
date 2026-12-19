import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * The audit log (Security §7): the pastor finds the Sabbath batch the treasurer posted in
 * spec 02, opens its values, and downloads the filtered log. The clerk has no such menu.
 */
test('the pastor finds who posted the Sabbath batch', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Audit log')
  await expect(page.getByRole('heading', { name: 'Audit log' })).toBeVisible()
  await page.getByLabel('Action').selectOption({ label: 'Posted' })
  await page.getByLabel('Record', { exact: true }).selectOption({ label: 'Receipt batch' })

  const row = page.getByRole('row').filter({ hasText: 'Posted' }).first()
  await expect(row).toContainText('Receipt batch')
  await row.getByRole('button', { name: 'Details' }).click()
  await expect(page.getByRole('table', { name: /^Values of entry/ })).toBeVisible()

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Excel' }).click()
  expect((await download).suggestedFilename()).toMatch(/^audit-log-\d{4}-\d{2}-\d{2}\.xlsx$/)
})

test('the clerk has no audit log', async ({ page }) => {
  await signIn(page, 'clerk')
  const nav = page.getByRole('navigation', { name: 'Main menu' })
  await expect(nav.getByRole('link', { name: 'Members' })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'Audit log' })).toHaveCount(0)
})
