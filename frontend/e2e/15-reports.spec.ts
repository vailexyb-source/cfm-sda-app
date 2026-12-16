import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * The printed lists (BR-RPT-09..11) read what the earlier specs recorded: the person
 * baptized (13), the asset sold (14) and this year's leadership (11). The screen shows
 * the same Kiswahili body as the files; Excel downloads here, as PDFs need Pango.
 */
test.describe.configure({ mode: 'serial' })

const year = String(new Date().getFullYear())

test('the clerk reads the membership reports and downloads the register', async ({ page }) => {
  await signIn(page, 'clerk')
  await openMenu(page, 'Member reports')
  await expect(page.getByRole('heading', { name: 'Membership reports' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'WASHIRIKI KWA HALI' })).toBeVisible()
  const changes = page.getByRole('region', { name: 'MABADILIKO KATIKA KIPINDI' })
  await expect(changes.getByRole('row', { name: /Wameingia kwa ubatizo/ })).toBeVisible()

  const report = page.getByLabel('Report', { exact: true })
  await report.selectOption({ label: 'Baptisms' })
  await expect(page.getByText('TAARIFA YA UBATIZO')).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Daudi Kimaro' })).toBeVisible()

  await report.selectOption({ label: 'Membership register' })
  await expect(page.getByText('DAFTARI LA WASHIRIKI')).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Daudi Kimaro' })).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Excel' }).click()
  expect((await download).suggestedFilename()).toBe('membership-register-active.xlsx')
})

test('the treasurer reads the asset register and what was disposed', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Asset reports')
  await expect(page.getByText('DAFTARI LA MALI ZA KANISA')).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Kinanda Yamaha' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'MUHTASARI KWA KUNDI' })).toBeVisible()

  await page.getByLabel('Report', { exact: true }).selectOption({ label: 'Disposed' })
  const sold = page.getByRole('row', { name: /Kinanda Yamaha/ })
  await expect(sold).toContainText('Kuuza')
  await expect(sold).toContainText('280,000.00')
})

test('the clerk downloads this year’s leadership list', async ({ page }) => {
  await signIn(page, 'clerk')
  await openMenu(page, 'Leadership')
  await page.getByRole('link', { name: `Leadership ${year}` }).click()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Excel' }).click()
  expect((await download).suggestedFilename()).toBe(`leadership-${year}.xlsx`)
})
