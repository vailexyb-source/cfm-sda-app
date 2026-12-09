import { expect, test } from '@playwright/test'

import { lastSabbath, openMenu, signIn } from './support.ts'

/**
 * The month's trust money goes to the Conference, and the statement balances are set
 * against the books. From the earlier journeys: the Sabbath batch (02) put 56,960 in trust
 * funds and 10,040 in local funds; the choir was paid 5,000 and returned 500 (06).
 */
test.describe.configure({ mode: 'serial' })

const [year, month] = lastSabbath().split('-')

test('the treasurer sends the month’s trust money to the Conference', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Conference remittances')
  await page.getByLabel('Month', { exact: true }).fill(`${year}-${month}`)
  const form = page.getByRole('form', { name: /trust money/ })
  await expect(form.getByTestId('month-outstanding')).toHaveText('56,960.00')
  // Each fund starts with what it still owes.
  await expect(form.getByTestId('remit-total')).toHaveText('56,960.00')
  const tithe = form.getByLabel('Amount to send for Tithe')
  await tithe.fill('50000.01')
  await form.getByRole('button', { name: 'Record remittance' }).click()
  await expect(form.getByText('At most 50,000.00')).toBeVisible()
  await tithe.fill('50000')
  await form.getByLabel('Reference (optional)').fill('TT-2026-01')
  const trust = form.getByLabel('From trust account')
  await trust.selectOption({ label: 'Trust account' })
  await form.getByRole('button', { name: 'Record remittance' }).click()

  await expect(page.getByText('Remittance of 56,960.00 recorded.')).toBeVisible()
  await expect(page.getByTestId('month-outstanding')).toHaveText('0.00')
  const sent = page.getByRole('table', { name: 'Remittances' })
  await expect(sent.getByRole('row', { name: /TT-2026-01/ })).toContainText('56,960.00')
})

test('the treasurer records the statement balances and they match the books', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Bank balances')
  const local = page.getByRole('region', { name: 'Local church' })
  await expect(local.getByText('1 account has no balance recorded.')).toBeVisible()

  const form = page.getByRole('form', { name: 'Record a statement balance' })
  for (const [account, balance] of [
    ['Local account', '5540'],
    ['Trust account', '0'],
  ]) {
    const choice = form.getByRole('option', { name: new RegExp(account) })
    await form.getByLabel('Account').selectOption((await choice.getAttribute('value')) ?? '')
    await form.getByLabel('Balance (TSh)').fill(balance)
    await form.getByRole('button', { name: 'Save balance' }).click()
    await expect(form.getByText('Balance saved.')).toBeVisible()
  }
  // Local: 10,040 posted - 5,000 paid + 500 returned. Trust: 56,960 posted - 56,960 sent.
  await expect(page.getByTestId('difference-LOCAL')).toHaveText('0.00')
  await expect(page.getByTestId('difference-CONFERENCE')).toHaveText('0.00')
  await expect(page.getByText(/has no balance recorded/)).toHaveCount(0)
})

test('the pastor reads the remittance statement and downloads it', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Remittance statement')
  const byMonth = page.getByRole('table', { name: 'By month' })
  const name = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' }).format(
    new Date(Number(year), Number(month) - 1, 1),
  )
  await expect(byMonth.getByRole('row', { name: new RegExp(name) }).getByRole('cell')).toHaveText([
    name,
    '56,960.00',
    '56,960.00',
    '0.00',
  ])
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Excel' }).click()
  expect((await download).suggestedFilename()).toBe(`fedha-za-konferensi-${year}.xlsx`)
})
