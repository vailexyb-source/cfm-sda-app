import { expect, test } from '@playwright/test'

import { openMenu, shown, signIn } from './support.ts'

test.describe.configure({ mode: 'serial' })

/** The first day of next month: after every receipt so far, so past figures never change. */
function nextMonth(): string {
  const now = new Date(new Date().toLocaleString('en-US', { timeZone: 'Africa/Dar_es_Salaam' }))
  const first = new Date(now.getFullYear(), now.getMonth() + 1, 1)
  return `${first.getFullYear()}-${String(first.getMonth() + 1).padStart(2, '0')}-01`
}

const from = nextMonth()
const card = `Split change for Combined Offering`

test('the treasurer proposes a new Combined Offering split', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Income categories')
  await page.getByRole('link', { name: 'Combined Offering' }).click()
  await page.getByRole('button', { name: 'Propose a new split' }).click()

  const dialog = page.getByRole('dialog', { name: 'Propose a new split' })
  await dialog.getByLabel('% 1').fill('60')
  await dialog.getByLabel('% 2').fill('30')
  await expect(dialog.getByText('Total: 90%')).toBeVisible()
  await dialog.getByRole('button', { name: 'Send for approval' }).click()
  await expect(dialog.getByText('The percentages must add up to exactly 100')).toBeVisible()

  await dialog.getByLabel('% 2').fill('40')
  await dialog.getByLabel('Applies from').fill(from)
  await dialog.getByLabel('Reason').fill('Conference circular on the new Combined Offering share')
  await dialog.getByRole('button', { name: 'Send for approval' }).click()
  await expect(dialog).toBeHidden()

  await openMenu(page, 'Split approvals')
  const proposal = page.getByRole('article', { name: card })
  await expect(proposal.getByText(`From ${shown(from)}`)).toBeVisible()
  await expect(proposal.getByRole('button', { name: 'Withdraw' })).toBeVisible()
  await expect(proposal.getByRole('button', { name: 'Approve' })).toHaveCount(0)
})

test('the pastor approves it', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Split approvals')
  const proposal = page.getByRole('article', { name: card })
  await proposal.getByRole('button', { name: 'Approve' }).click()
  const dialog = page.getByRole('dialog', { name: 'Approve' })
  await expect(dialog.getByText(`From ${shown(from)}`)).toBeVisible()
  await dialog.getByRole('button', { name: 'Approve' }).click()
  await expect(dialog).toBeHidden()
  await expect(page.getByText('No split changes are waiting.')).toBeVisible()
})
