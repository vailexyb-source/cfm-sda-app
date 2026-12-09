import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * Paying the choir's approved request (05-requests): the treasurer pays it from the local
 * offering fund, posts the voucher, the choir leader confirms receipt and accounts for the
 * money. Then a voucher raised directly, approved by the pastor, that the fund cannot pay.
 */
test.describe.configure({ mode: 'serial' })

let voucherUrl = ''

test('the treasurer pays the approved request and posts its voucher', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Fund requests')
  await page.getByRole('tab', { name: 'All' }).click()
  await page.getByRole('link', { name: /FR-\d{4}-0001/ }).click()
  await page.getByRole('button', { name: 'Pay' }).click()
  const dialog = page.getByRole('dialog', { name: 'Pay' })
  // Only local funds pay (BRL-06): the Conference's share is not offered.
  const fund = dialog.getByLabel('Paid from fund')
  await expect(fund.locator('option', { hasText: 'Combined Offering 58%' })).toHaveCount(0)
  await fund.selectOption({ label: 'Combined Offering 42%' })
  // The whole 120,000 approved is more than the fund holds (5,040 posted so far).
  await dialog.getByRole('button', { name: 'Pay' }).click()
  await expect(dialog.getByText('The fund does not hold enough money')).toBeVisible()
  await dialog.getByLabel('Amount paid (TSh)').fill('5000')
  await dialog.getByRole('button', { name: 'Pay' }).click()
  await expect(dialog).toBeHidden()

  await page.getByRole('link', { name: /PV-\d{4}-0001/ }).click()
  voucherUrl = new URL(page.url()).pathname
  // The pastor's approval of the request approved the voucher.
  await expect(page.getByText(/Approved by: /)).toBeVisible()
  await page.getByRole('button', { name: 'Post' }).click()
  await expect(page.getByText('Posted', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Post' })).toHaveCount(0)
})

test('the choir leader confirms receipt and accounts for the money', async ({ page }) => {
  await signIn(page, 'leader')
  await openMenu(page, 'Fund requests')
  await page.getByRole('tab', { name: 'My requests' }).click()
  await page.getByRole('link', { name: /FR-\d{4}-0001/ }).click()
  await page.getByRole('button', { name: 'Confirm receipt' }).click()
  const received = page.getByRole('dialog', { name: 'Confirm receipt' })
  await expect(received.getByLabel('Amount received (TSh)')).toHaveValue('5000.00')
  await received.getByRole('button', { name: 'Confirm receipt' }).click()
  await expect(received).toBeHidden()

  await page.getByRole('button', { name: 'Account for the money' }).click()
  const retire = page.getByRole('dialog', { name: 'Account for the money' })
  await retire.getByLabel('Amount spent (TSh)').fill('4500')
  await expect(retire.getByTestId('amount-returned')).toHaveText('500.00')
  await retire.getByRole('button', { name: 'Account for the money' }).click()
  await expect(retire).toBeHidden()
  await expect(page.getByRole('list', { name: 'Steps' }).getByRole('listitem')).toHaveCount(7)
})

test('a voucher the fund cannot pay is refused, then voided', async ({ page, browser }) => {
  await signIn(page, 'treasurer')
  // A posted voucher whose money was received cannot be voided any more.
  await page.goto(voucherUrl)
  await expect(page.getByRole('heading', { name: /PV-\d{4}-0001/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Void' })).toHaveCount(0)

  await openMenu(page, 'Payment vouchers')
  await page.getByRole('button', { name: 'New payment voucher' }).click()
  const dialog = page.getByRole('dialog', { name: 'New payment voucher' })
  await dialog.getByLabel('Department').selectOption({ label: 'Choir/Music' })
  await dialog.getByLabel('Payee').fill('Electric company')
  await dialog.getByLabel('Amount (TSh)').fill('1000')
  await dialog.getByLabel('Description').fill('Electricity for the choir room')
  await dialog.getByLabel('Paid from fund').selectOption({ label: 'Combined Offering 42%' })
  await dialog.getByRole('button', { name: 'Prepare voucher' }).click()
  await expect(page.getByRole('heading', { name: /PV-\d{4}-0002/ })).toBeVisible()
  const draftUrl = new URL(page.url()).pathname
  // The one who prepared it does not approve it.
  await expect(page.getByRole('button', { name: 'Approve' })).toHaveCount(0)

  const pastorContext = await browser.newContext()
  const pastor = await pastorContext.newPage()
  await signIn(pastor, 'pastor')
  await pastor.goto(draftUrl)
  await pastor.getByRole('button', { name: 'Approve' }).click()
  await expect(pastor.getByText(/Approved by: /)).toBeVisible()
  await pastorContext.close()

  // 5,040 posted, 5,000 paid, 500 returned: 540 left, less than 1,000.
  await page.reload()
  await page.getByRole('button', { name: 'Post' }).click()
  await expect(
    page.getByText('The fund does not hold enough money for this payment.'),
  ).toBeVisible()
  await page.getByRole('button', { name: 'Void' }).click()
  const voiding = page.getByRole('dialog', { name: 'Void' })
  await voiding.getByRole('textbox').fill('Paid from the building fund instead')
  await voiding.getByRole('button', { name: 'Void' }).click()
  await expect(page.getByText(/Paid from the building fund instead/)).toBeVisible()
})

test('the expenditure register shows what was paid', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Expenditure (Matumizi)')
  const table = page.getByRole('table', { name: 'Expenditure (Matumizi)' })
  await expect(table.getByRole('link', { name: /PV-\d{4}-0001/ })).toBeVisible()
  await expect(table.getByRole('link', { name: /PV-\d{4}-0002/ })).toHaveCount(0)
  await expect(page.getByTestId('expenditure-total')).toHaveText('5,000.00')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Excel' }).click()
  expect((await download).suggestedFilename()).toMatch(/^matumizi-.*\.xlsx$/)
})
