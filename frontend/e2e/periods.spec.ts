import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

test.describe.configure({ mode: 'serial' })

const now = new Date(new Date().toLocaleString('en-US', { timeZone: 'Africa/Dar_es_Salaam' }))
const name = (d: Date) =>
  new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' }).format(d)
const thisMonth = name(now)
const lastMonthDate = new Date(now.getFullYear(), now.getMonth() - 1, 1)
const lastMonth = name(lastMonthDate)

async function showYear(page: import('@playwright/test').Page, year: number) {
  while (true) {
    const shown = Number(
      await page.getByRole('group', { name: 'Year' }).locator('span').innerText(),
    )
    if (shown === year) return
    await page
      .getByRole('button', {
        name: shown < year ? new RegExp(`${shown + 1} →`) : new RegExp(`← ${shown - 1}`),
      })
      .click()
  }
}

test('the treasurer closes last month; this month is not over yet', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Month close')
  await expect(page.getByRole('listitem', { name: thisMonth })).toContainText(
    'The month is not over yet',
  )

  await showYear(page, lastMonthDate.getFullYear())
  const row = page.getByRole('listitem', { name: lastMonth })
  await expect(row).toContainText('Ready to close')
  await row.getByRole('button', { name: `Close ${lastMonth}` }).click()
  const dialog = page.getByRole('dialog', { name: `Close ${lastMonth}` })
  await dialog.getByRole('button', { name: 'Close month' }).click()
  await expect(dialog).toBeHidden()
  await expect(row).toContainText('Closed by E2E Treasurer')

  // Nothing can be entered for a closed month.
  await openMenu(page, 'Weekly receipts')
  await page.getByRole('button', { name: 'New batch' }).click()
  const batch = page.getByRole('dialog', { name: 'New batch' })
  const day = new Date(lastMonthDate.getFullYear(), lastMonthDate.getMonth(), 10)
  const iso = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-10`
  await batch.getByLabel('Type').selectOption({ label: 'Special' })
  await batch.getByLabel('Week-ending date').fill(iso)
  await batch.getByRole('button', { name: 'Continue' }).click()
  await expect(batch.getByText('That month is closed.')).toBeVisible()
})

test('the administrator reopens it with a reason', async ({ page }) => {
  await signIn(page, 'admin')
  await openMenu(page, 'Month close')
  await showYear(page, lastMonthDate.getFullYear())
  const row = page.getByRole('listitem', { name: lastMonth })
  await row.getByRole('button', { name: `Reopen ${lastMonth}` }).click()
  const dialog = page.getByRole('dialog', { name: `Reopen ${lastMonth}` })
  await dialog.getByLabel('Reason').fill('The pastor asked: a receipt was typed in the wrong week')
  await dialog.getByRole('button', { name: 'Reopen' }).click()
  await expect(dialog).toBeHidden()
  await expect(row).toContainText('Reopened by E2E Admin')
  await expect(row.getByText('Open', { exact: true })).toBeVisible()
})
