import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * The treasurer registers an instrument with a warranty ending soon (amber badge), then
 * asks to dispose of it by sale; the pastor approves with the board minute; the treasurer
 * records the sale and the asset is disposed of for good (BR-AST-01..05, BRL-10). The pastor's
 * dashboard shows the asset expiring and the disposal waiting.
 */
test.describe.configure({ mode: 'serial' })

function inDays(days: number): string {
  const day = new Date(new Date().toLocaleString('en-US', { timeZone: 'Africa/Dar_es_Salaam' }))
  day.setDate(day.getDate() + days)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`
}

test('the treasurer registers an asset and asks to dispose of it', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Assets')
  await page.getByRole('button', { name: 'Register an asset' }).click()
  const dialog = page.getByRole('dialog', { name: 'Register an asset' })
  await dialog.getByLabel('Name').fill('Kinanda Yamaha')
  await dialog
    .getByLabel('Category')
    .selectOption({ label: 'Vyombo vya muziki (Musical instruments)' })
  await dialog.getByLabel('Cost or value (TZS)').fill('1250000')
  await dialog.getByLabel('Location').fill('Kanisani')
  await dialog.getByLabel('Expiry date').fill(inDays(10))
  await dialog.getByLabel('What expires').selectOption({ label: 'Warranty' })
  await dialog.getByRole('button', { name: 'Register', exact: true }).click()

  await expect(page.getByRole('heading', { name: 'Kinanda Yamaha' })).toBeVisible()
  await expect(page.getByText('MKG-MUS-0001')).toBeVisible()
  await expect(page.getByText('Warranty expires in 10 days')).toBeVisible()

  await page.getByRole('button', { name: 'Request disposal' }).click()
  const dispose = page.getByRole('dialog', { name: 'Request disposal' })
  await dispose.getByLabel('Method').selectOption({ label: 'Sale' })
  await dispose.getByLabel('Reason').fill('Kimechakaa, kanisa limenunua kipya')
  await dispose.getByLabel('Expected proceeds (TZS)').fill('300000')
  await dispose.getByRole('button', { name: 'Request disposal' }).click()
  await expect(dispose).toHaveCount(0)
  await expect(page.getByText('Pending disposal').first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Request disposal' })).toHaveCount(0)
})

test('the pastor approves the disposal with the board minute', async ({ page }) => {
  await signIn(page, 'pastor')
  // The dashboard warns of the warranty ending and of the disposal to decide (BR-AST-03).
  const alerts = page.getByRole('region', { name: 'Assets needing attention' })
  await expect(alerts.getByRole('link', { name: 'Kinanda Yamaha' })).toBeVisible()
  await expect(alerts.getByText('Warranty expires in 10 days')).toBeVisible()
  const todo = page.getByRole('region', { name: 'Waiting for you' })
  await todo.getByRole('link', { name: /Asset disposals to decide/ }).click()
  await expect(page.getByRole('heading', { name: 'Asset disposals' })).toBeVisible()
  await page.getByRole('button', { name: 'Approve' }).click()
  const dialog = page.getByRole('dialog', { name: 'Approve' })
  await dialog.getByLabel('Board minute').fill('Bodi 12/2026')
  await dialog.getByRole('button', { name: 'Approve' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByText('Approved', { exact: true })).toBeVisible()
})

test('the treasurer records the sale; the asset no longer changes', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Assets')
  await page.getByRole('link', { name: 'Kinanda Yamaha' }).click()
  await page.getByRole('button', { name: 'Complete' }).click()
  const dialog = page.getByRole('dialog', { name: 'Complete' })
  await dialog.getByLabel('Proceeds (TZS)').fill('280000')
  await dialog.getByLabel('Buyer or recipient').fill('Shule ya Msingi Themi')
  await dialog.getByRole('button', { name: 'Complete' }).click()
  await expect(dialog).toHaveCount(0)

  await expect(page.getByText(/no longer changes/)).toBeVisible()
  await expect(page.getByRole('button', { name: /Change details|Request disposal/ })).toHaveCount(0)
  await expect(page.getByText('Buyer or recipient: Shule ya Msingi Themi')).toBeVisible()
  await expect(page.getByText(/Pending disposal → Disposed/)).toBeVisible()
})
