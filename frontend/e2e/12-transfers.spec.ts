import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * A member moves to another church: the clerk records the request (adding the receiving
 * church on the way), the board approves, the letter goes out, and the member becomes
 * "Transferred out" only when the other church confirms (BR-TRF-03).
 */
test.describe.configure({ mode: 'serial' })

test('the clerk takes a transfer out from request to completion', async ({ page }) => {
  await signIn(page, 'clerk')
  await openMenu(page, 'Members')
  await page.getByRole('link', { name: 'Register member' }).click()
  await page.getByLabel('First name').fill('Yusufu')
  await page.getByLabel('Surname').fill('Kilonzo')
  await page.getByLabel('Gender').selectOption({ label: 'Male' })
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('heading', { name: 'Yusufu Kilonzo' })).toBeVisible()

  await openMenu(page, 'Transfers')
  await page.getByRole('button', { name: 'Transfer out' }).click()
  const dialog = page.getByRole('dialog', { name: 'Transfer out' })
  await dialog.getByLabel('Member').fill('Kilonzo')
  await dialog.getByRole('option', { name: /Yusufu Kilonzo/ }).click()
  await dialog.getByRole('button', { name: 'Church not on the list?' }).click()
  await dialog.getByLabel('Church name').fill('Ngarenaro')
  await dialog.getByLabel('District').fill('Arusha')
  await dialog.getByRole('button', { name: 'Add church' }).click()
  await expect(dialog.getByLabel('Receiving church')).toHaveValue(/\d+/)
  await dialog.getByLabel('Reason for moving').fill('Work in Arusha')
  await dialog.getByRole('button', { name: 'Record' }).click()
  await expect(page.getByRole('heading', { name: 'Yusufu Kilonzo moves out' })).toBeVisible()

  async function take(step: string, fill?: () => Promise<void>) {
    await page.getByRole('button', { name: step, exact: true }).click()
    const stepDialog = page.getByRole('dialog', { name: step })
    if (fill) await fill()
    await stepDialog.getByRole('button', { name: step }).click()
    await expect(stepDialog).toHaveCount(0)
  }

  await take('Board approved', () =>
    page.getByRole('dialog').getByLabel('Board minute').fill('Board 9/2026'),
  )
  await expect(page.getByText(/^BU-\d{4}-0001$/).first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Download letter (PDF)' })).toBeVisible()
  await expect(page.getByText('Active', { exact: true })).toBeVisible()

  await take('Letter sent')
  await take('Received there')
  await expect(page.getByText('Completed', { exact: true })).toBeVisible()
  await expect(page.getByText('Transferred out', { exact: true })).toBeVisible()

  await page.getByRole('link', { name: 'Yusufu Kilonzo' }).click()
  const history = page.getByRole('heading', { name: 'Transfers' }).locator('..')
  await expect(history).toContainText('Moving out: Ngarenaro, Arusha')
})

test('the pastor reads the transfer without steps to take', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Transfers')
  await page.getByLabel('In progress only').uncheck()
  await page.getByRole('link', { name: 'Yusufu Kilonzo' }).click()
  await expect(page.getByRole('heading', { name: 'Yusufu Kilonzo moves out' })).toBeVisible()
  await expect(page.getByRole('button', { name: /Board|Letter|Withdraw|Reject/ })).toHaveCount(0)
})
