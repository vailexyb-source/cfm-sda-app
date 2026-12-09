import { expect, test } from '@playwright/test'

import { lastSabbath, signIn } from './support.ts'

/**
 * The home screen after the earlier journeys: 56,960 trust and 10,040 local income posted
 * (02), 5,000 paid to the choir and 500 returned (06).
 */
const [year, month] = lastSabbath().split('-')

test('the pastor sees the year so far and the monthly trend', async ({ page }) => {
  await signIn(page, 'pastor')
  const ytd = page.getByRole('article', { name: 'Fiscal year to date' })
  await expect(ytd.getByTestId('income-year')).toHaveText('67,000.00')
  await expect(ytd.getByRole('definition')).toHaveText(['56,960.00', '10,040.00', '4,500.00'])

  const chart = page.getByRole('img', { name: 'Income and spending, last 12 months' })
  await expect(chart).toBeVisible()
  await page.getByText('Show as a table').click()
  const name = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' }).format(
    new Date(Number(year), Number(month) - 1, 1),
  )
  await expect(
    page.getByRole('row', { name: new RegExp(`^${name}`) }).getByRole('cell'),
  ).toHaveText(['56,960.00', '10,040.00', '4,500.00'])
  await expect(page.getByRole('region', { name: 'Waiting for you' })).toBeVisible()
})

test('the clerk sees membership but not the money', async ({ page }) => {
  await signIn(page, 'clerk')
  await expect(page.getByRole('heading', { name: 'Membership' })).toBeVisible()
  await expect(page.getByTestId('members-active')).not.toHaveText('0')
  await expect(page.getByRole('article')).toHaveCount(0)
  await expect(page.getByRole('img')).toHaveCount(0)
})
