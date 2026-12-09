import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * The year to date against this year's budget (08), read for December so the budget to
 * date is the whole annual budget (the fiscal year starts in January). Actuals from the
 * earlier journeys: Tithe 50,000 and Combined Offering 42% 5,040 posted (02); the choir
 * spent 5,000 and returned 500 (06); the local statement balance is 5,540 (07).
 */
const year = String(new Date().getFullYear())

test('the pastor compares the year to date with the budget', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Income & Expenditure')
  await page.getByLabel('Month', { exact: true }).fill(`${year}-12`)
  await expect(page.getByText(`Month 12 of fiscal year ${year}`)).toBeVisible()
  await expect(page.getByRole('link', { name: `${year} budget, revision 0` })).toBeVisible()

  const table = page.getByRole('table')
  const row = (name: string) => table.getByRole('row', { name: new RegExp(`^${name}`) })
  // Actual, annual budget, budget to date, variance (income: actual - budget).
  await expect(row('Tithe').getByRole('cell')).toHaveText([
    '50,000.00',
    '1,200,000.00',
    '1,200,000.00',
    '-1,150,000.00',
  ])
  await expect(row('Camp Meeting').getByRole('cell').last()).toHaveText('-48,000.00')
  await expect(row('Combined Offering 42%').getByRole('cell')).toHaveText([
    '5,040.00',
    '300,000.00',
    '300,000.00',
    '-294,960.00',
  ])
  // Spending: budget - actual, so being under budget is positive.
  await expect(row('Choir/Music').getByRole('cell')).toHaveText([
    '4,500.00',
    '120,000.00',
    '120,000.00',
    '115,500.00',
  ])

  // Salio: 10,040 local income - 4,500 spent, the same as the bank statement.
  await expect(page.getByText('Balance (local income − spending)')).toBeVisible()
  const balances = page.locator('dl')
  await expect(balances).toContainText('5,540.00')
  await expect(balances.getByText('0.00', { exact: true })).toBeVisible()

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Excel' }).click()
  expect((await download).suggestedFilename()).toBe(`mapato-na-matumizi-${year}-12.xlsx`)
})
