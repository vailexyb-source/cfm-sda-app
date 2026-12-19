import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * This year's leadership: the clerk prepares it as a draft, appoints Neema Mwakalinga
 * (registered in 02-sabbath) as choir leader and makes it current. Her profile then shows
 * the post, and everyone signed in can see who leads the choir.
 */
test.describe.configure({ mode: 'serial' })

const year = String(new Date().getFullYear())

test('the clerk prepares and starts this year’s leadership', async ({ page }) => {
  await signIn(page, 'clerk')
  await openMenu(page, 'Leadership')
  await page.getByRole('button', { name: 'New leadership year' }).click()
  const dialog = page.getByRole('dialog', { name: 'New leadership year' })
  await dialog.getByLabel('Year').fill(year)
  await dialog.getByLabel('Start date').fill(`${year}-01-01`)
  await dialog.getByLabel('End date').fill(`${year}-12-31`)
  await dialog.getByRole('button', { name: 'Create draft' }).click()
  await expect(page.getByRole('heading', { name: `Leadership ${year}` })).toBeVisible()

  const choir = page.locator('details', { hasText: 'Choir/Music' })
  await choir.getByText('Choir/Music').click()
  await choir.getByRole('button', { name: 'Appoint Leader' }).click()
  const appoint = page.getByRole('dialog', { name: 'Appoint Leader' })
  await appoint.getByLabel('Member').fill('Mwakalinga')
  await appoint.getByRole('option', { name: /Neema Mwakalinga/ }).click()
  await appoint.getByRole('button', { name: 'Appoint' }).click()
  await expect(appoint).toHaveCount(0)
  await expect(choir.locator('summary')).toContainText('Neema Mwakalinga')
  // The choir has one leader: nobody else can be added.
  await expect(choir.getByRole('button', { name: 'Appoint Leader' })).toHaveCount(0)

  await page.getByRole('button', { name: 'Make this leadership current' }).click()
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Make this leadership current' })
    .click()
  await expect(page.getByText('Current', { exact: true })).toBeVisible()

  await choir.getByRole('link', { name: 'Neema Mwakalinga' }).click()
  const posts = page.getByRole('heading', { name: 'Leadership positions' }).locator('..')
  await expect(posts).toContainText(`Leadership ${year}`)
  await expect(posts).toContainText('Leader — Choir/Music')
})

test('the head deacon sees who leads, without changing anything', async ({ page }) => {
  await signIn(page, 'deacon')
  await openMenu(page, 'Leadership')
  await page.getByRole('link', { name: `Leadership ${year}` }).click()
  await expect(
    page.locator('details', { hasText: 'Choir/Music' }).locator('summary'),
  ).toContainText('Neema Mwakalinga')
  await expect(page.getByRole('button', { name: /Appoint|Edit|Close this/ })).toHaveCount(0)
})
