import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * This year's budget: the treasurer prepares it (Makambi as 4% of Zaka) and the pastor
 * approves it with the board minute. Later changes go through a revision.
 */
test.describe.configure({ mode: 'serial' })

const year = String(new Date().getFullYear())

test('the treasurer prepares this year’s budget', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Budgets')
  await page.getByRole('button', { name: 'New budget' }).click()
  const dialog = page.getByRole('dialog', { name: 'New budget' })
  await dialog.getByLabel('Fiscal year').fill(year)
  await dialog.getByRole('button', { name: 'Create draft' }).click()
  await expect(page.getByRole('heading', { name: `Budget ${year}, revision 0` })).toBeVisible()

  const conference = page.getByRole('region', { name: 'Conference (trust) income' })
  await conference.getByLabel('Amount for Tithe').fill('1200000')
  await conference.getByLabel('Formula for Camp Meeting').fill('PCT:C_ZAKA:4')
  await expect(conference.getByText('= 48,000.00')).toBeVisible()
  const local = page.getByRole('region', { name: 'Church (local) income' })
  await local.getByLabel('Amount for Combined Offering 42%').fill('300000')
  const spending = page.getByRole('region', { name: 'Spending by department' })
  await spending.getByLabel('Amount for Choir/Music').fill('120000')
  await page.getByRole('button', { name: 'Save draft' }).click()
  await expect(page.getByText('Saved.')).toBeVisible()
  // The one who prepared it does not approve it.
  await expect(page.getByRole('button', { name: 'Approve budget' })).toHaveCount(0)
})

test('the pastor approves it with the board minute', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Budgets')
  await page.getByRole('link', { name: `Budget ${year}` }).click()
  await expect(page.getByRole('region', { name: 'Conference (trust) income' })).toContainText(
    '1,248,000.00',
  )
  await page.getByRole('button', { name: 'Approve budget' }).click()
  const dialog = page.getByRole('dialog', { name: 'Approve budget' })
  await dialog.getByLabel('Board minute reference').fill('Board 1/2026, item 4')
  await dialog.getByRole('button', { name: 'Approve budget' }).click()
  await expect(page.getByText(/Approved by .* \(minute Board 1\/2026, item 4\)/)).toBeVisible()
})

test('after approval the budget changes only through a revision', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Budgets')
  await page.getByRole('link', { name: `Budget ${year}` }).click()
  await expect(page.getByRole('button', { name: 'Revise' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Save draft' })).toHaveCount(0)
})
