import { expect, test, type Page } from '@playwright/test'

import { lastSabbath, openMenu, shown, signIn } from './support.ts'

/**
 * One Sabbath from the collection to the Conference report, each step by the role that
 * does it in the church: clerk, treasurer, head deacon, treasurer again, pastor.
 *
 *   Row 1, member Neema Mwakalinga: Tithe 50,000 + Combined Offering 10,000 + Building 5,000
 *   Row 2, a visitor:               Combined Offering 2,000
 *   Combined Offering splits 58% Conference / 42% local, so
 *   trust (Conference) = 50,000 + 5,800 + 1,160 = 56,960; local = 4,200 + 5,000 + 840 = 10,040
 */
test.describe.configure({ mode: 'serial' })

const sabbath = lastSabbath()
let batchUrl = ''

async function grid(page: Page) {
  await page.goto(batchUrl)
  await expect(page.getByRole('heading', { name: new RegExp(shown(sabbath)) })).toBeVisible()
}

test('the clerk registers a member', async ({ page }) => {
  await signIn(page, 'clerk')
  await openMenu(page, 'Members')
  await page.getByRole('link', { name: 'Register member' }).click()
  await page.getByLabel('First name').fill('Neema')
  await page.getByLabel('Surname').fill('Mwakalinga')
  await page.getByLabel('Gender').selectOption({ label: 'Female' })
  await page.getByLabel('Phone', { exact: true }).fill('0712 345 678')
  await page.getByRole('button', { name: 'Save' }).click()

  await expect(page.getByRole('heading', { name: 'Neema Mwakalinga' })).toBeVisible()
  await expect(page.getByText('+255712345678')).toBeVisible()

  await openMenu(page, 'Members')
  await page.getByLabel('Search', { exact: true }).fill('0712345678')
  await expect(page.getByRole('link', { name: /Neema Mwakalinga/ })).toBeVisible()
})

test('the treasurer sets up the trust and local bank accounts', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Bank accounts')
  for (const [name, fund, last4] of [
    ['Trust account', 'Conference (trust funds)', '1234'],
    ['Local account', 'Local church', '5678'],
  ]) {
    await page.getByRole('button', { name: 'New bank account' }).click()
    const dialog = page.getByRole('dialog', { name: 'New bank account' })
    await dialog.getByLabel('Name').fill(name)
    await dialog.getByLabel('Bank or provider').fill('NMB')
    await dialog.getByLabel('Account type').selectOption({ label: 'Bank' })
    await dialog.getByLabel('Last 4 digits of the account number').fill(last4)
    await dialog.getByLabel('Fund type').selectOption({ label: fund })
    await dialog.getByRole('button', { name: 'Save' }).click()
    await expect(dialog).toBeHidden()
    await expect(page.getByRole('cell', { name: `•••• ${last4}` })).toBeVisible()
  }
})

test('the treasurer enters the Sabbath receipts and counts the cash', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Weekly receipts')
  await page.getByRole('button', { name: 'New batch' }).click()
  const dialog = page.getByRole('dialog', { name: 'New batch' })
  await dialog.getByLabel('Week-ending date').fill(sabbath)
  await dialog.getByRole('button', { name: 'Continue' }).click()
  await expect(page).toHaveURL(/\/receipts\/\d+$/)
  batchUrl = new URL(page.url()).pathname

  // Row 1: a member chosen by type-ahead.
  await page.getByRole('combobox', { name: 'Giver, row 1' }).fill('Neema')
  await page.getByRole('option', { name: /Neema Mwakalinga/ }).click()
  await page.getByLabel('Tithe, row 1').fill('50000')
  await page.getByLabel('Combined Offering, row 1').fill('10000')
  await page.getByLabel('Building, row 1').fill('5000')

  // Row 2: a visitor, typed by name.
  await page.getByLabel('Giver type, row 2').selectOption({ label: 'Visitor' })
  await page.getByLabel('Giver, row 2').fill('Yohana Mgeni')
  await page.getByLabel('Combined Offering, row 2').fill('2000')

  await page.getByRole('button', { name: 'Save grid' }).click()
  await expect(page.getByText('Saved.')).toBeVisible()
  await expect(page.getByTestId('batch-total')).toHaveText('67,000.00')
  await expect(page.getByLabel('Receipt number, row 1')).toHaveValue(/^A-\d{6}$/)

  // 6 x 10,000 + 3 x 2,000 + 1 x 1,000 = 67,000: no difference.
  await page.getByLabel('Number of 10,000').fill('6')
  await page.getByLabel('Number of 2,000').fill('3')
  await page.getByLabel('Number of 1,000').fill('1')
  await expect(page.getByTestId('cash-counted')).toHaveText('67,000.00')
  await page.getByRole('button', { name: 'Save count' }).click()
  await expect(page.getByTestId('cash-difference')).toHaveText('0.00')

  await page.getByRole('button', { name: 'Submit for checking' }).click()
  await expect(page.getByText('Submitted', { exact: true })).toBeVisible()
  await expect(page.getByText('You prepared this batch: someone else verifies it.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Verify' })).toHaveCount(0)
})

test('the head deacon verifies it and the treasurer posts it', async ({ page }) => {
  await signIn(page, 'deacon')
  await grid(page)
  await page.getByRole('button', { name: 'Verify' }).click()
  const dialog = page.getByRole('dialog', { name: 'Verify' })
  await expect(dialog.getByText('The cash matches the receipts.')).toBeVisible()
  await dialog.getByRole('button', { name: 'Verify' }).click()
  await expect(page.getByText('Verified', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Post' })).toHaveCount(0) // only the treasurer

  await page.context().clearCookies()
  await signIn(page, 'treasurer')
  await grid(page)
  await page.getByRole('button', { name: 'Post' }).click()
  await expect(page.getByText('Posted', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Save grid' })).toHaveCount(0)
})

test('the treasurer banks the trust and local money', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Bank deposits')
  for (const [account, amount, slip] of [
    ['Trust account', '56960', 'TR-001'],
    ['Local account', '10040', 'LC-001'],
  ]) {
    await page.getByRole('button', { name: 'Record deposit' }).click()
    const dialog = page.getByRole('dialog', { name: 'Record deposit' })
    const choice = dialog.getByRole('option', { name: new RegExp(account) })
    await dialog.getByLabel('Account').selectOption((await choice.getAttribute('value')) ?? '')
    await dialog.getByLabel('Slip number').fill(slip)
    await dialog.getByRole('checkbox', { name: new RegExp(shown(sabbath)) }).check()
    await expect(dialog.getByLabel(`Amount from batch ${shown(sabbath)}`)).toHaveValue(/./)
    await dialog.getByLabel(`Amount from batch ${shown(sabbath)}`).fill(amount)
    await dialog.getByLabel('Slip total').fill(amount)
    await dialog.getByRole('button', { name: 'Save deposit' }).click()
    await expect(dialog).toBeHidden()
    await expect(page.getByRole('cell', { name: slip })).toBeVisible()
  }

  await page.getByRole('link', { name: 'Collected vs banked' }).first().click()
  // Collected, banked, difference: trust, then local.
  await expect(
    page
      .getByRole('row', { name: /Month total/ })
      .first()
      .getByRole('cell'),
  ).toHaveText(['56,960.00', '56,960.00', '0.00', '10,040.00', '10,040.00', '0.00'])
})

test('the pastor reads the Taarifa ya Mwezi and downloads it', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Monthly report (Taarifa ya Mwezi)')
  const [year, month] = sabbath.split('-')
  await page.getByLabel('Month', { exact: true }).fill(`${year}-${month}`)
  const totals = page.getByRole('row', { name: /^Total/ })
  await expect(totals.nth(0).getByRole('cell').last()).toHaveText('56,960.00') // trust
  await expect(totals.nth(1).getByRole('cell').last()).toHaveText('10,040.00') // local
  await expect(
    page
      .getByRole('row', { name: /Total income/ })
      .getByRole('cell')
      .last(),
  ).toHaveText('67,000.00')

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: /Excel/ }).click()
  expect((await download).suggestedFilename()).toMatch(/\.xlsx$/)
})
