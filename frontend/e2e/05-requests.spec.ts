import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * The Fomu ya Maombi ya Fedha: the choir leader asks, the choir's elder approves, the
 * treasurer checks the money, the pastor approves a smaller amount.
 */
test.describe.configure({ mode: 'serial' })

let requestUrl = ''

test('the choir leader sends a fund request', async ({ page }) => {
  await signIn(page, 'leader')
  await openMenu(page, 'Fund requests')
  await page.getByRole('button', { name: 'New fund request' }).click()
  const dialog = page.getByRole('dialog', { name: 'New fund request' })
  // A department leader asks only for their own department.
  await expect(dialog.getByLabel('Department').locator('option')).toHaveText([
    '— Choose —',
    'Choir/Music',
  ])
  await dialog.getByLabel('Department').selectOption({ label: 'Choir/Music' })
  await dialog.getByLabel('Amount requested (TSh)').fill('150000')
  await dialog.getByLabel('Purpose').fill('New speakers for the choir')
  await dialog.getByRole('button', { name: 'Send request' }).click()

  await expect(page).toHaveURL(/\/fund-requests\/\d+$/)
  requestUrl = new URL(page.url()).pathname
  await expect(page.getByRole('heading', { name: /Fund request FR-\d{4}-0001/ })).toBeVisible()
  await expect(page.getByText('Waiting for the elder')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Withdraw request' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Approve' })).toHaveCount(0)
})

test('the choir elder finds it waiting and approves it', async ({ page }) => {
  await signIn(page, 'elder')
  await openMenu(page, 'Fund requests')
  await expect(page.getByRole('tab', { name: 'Waiting for me' })).toHaveAttribute(
    'aria-selected',
    'true',
  )
  await page.getByRole('link', { name: /FR-\d{4}-0001/ }).click()
  await page.getByRole('button', { name: 'Approve' }).click()
  const dialog = page.getByRole('dialog', { name: 'Approve' })
  await dialog.getByLabel('Note (optional)').fill('The old speakers are broken')
  await dialog.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText('Waiting for the funds check')).toBeVisible()
  await expect(page.getByText('“The old speakers are broken”')).toBeVisible()
})

test('the treasurer sees the fund balances and confirms the money is there', async ({ page }) => {
  await signIn(page, 'treasurer')
  await page.goto(requestUrl)
  const funds = page.getByRole('region', { name: 'Local fund balances' })
  // Posted earlier in the Sabbath journey: 4,200 + 840 combined offering, 5,000 building.
  await expect(funds.getByRole('row', { name: /Combined Offering 42%/ })).toContainText('5,040.00')
  await expect(funds.getByRole('row', { name: /All local funds/ })).toContainText('10,040.00')
  await page.getByRole('button', { name: 'Check funds' }).click()
  const dialog = page.getByRole('dialog', { name: 'Check funds' })
  await expect(dialog.getByText('Is there money for 150,000.00?')).toBeVisible()
  await dialog.getByRole('button', { name: 'Funds available' }).click()
  await expect(page.getByText('Waiting for the pastor')).toBeVisible()
})

test('the pastor approves a smaller amount', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Fund requests')
  await page.getByRole('link', { name: /FR-\d{4}-0001/ }).click()
  await page.getByRole('button', { name: 'Approve amount' }).click()
  const dialog = page.getByRole('dialog', { name: 'Approve amount' })
  await dialog.getByLabel('Amount approved (TSh)').fill('150001')
  await dialog.getByRole('button', { name: 'Approve amount' }).click()
  await expect(dialog.getByText('cannot be more than the amount requested')).toBeVisible()
  await dialog.getByLabel('Amount approved (TSh)').fill('120000')
  await dialog.getByRole('button', { name: 'Approve amount' }).click()
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('main').getByText('Approved', { exact: true }).first()).toBeVisible()
  await expect(page.getByTestId('amount-approved')).toHaveText('120,000.00')
  await expect(page.getByRole('list', { name: 'Steps' }).getByRole('listitem')).toHaveCount(4)
})
