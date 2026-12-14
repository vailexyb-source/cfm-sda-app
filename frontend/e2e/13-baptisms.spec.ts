import { expect, test } from '@playwright/test'

import { openMenu, signIn } from './support.ts'

/**
 * The clerk records a baptism that took place today and adds the person baptized: they
 * become a member who joined by baptism and get a certificate number (BR-BAP-01..04).
 * The pastor then reads the year's baptisms with their total (BR-BAP-05).
 */
test.describe.configure({ mode: 'serial' })

test('the clerk records a baptism and the person baptized', async ({ page }) => {
  await signIn(page, 'clerk')
  await openMenu(page, 'Baptisms')
  await page.getByRole('button', { name: 'Record a baptism' }).click()
  const dialog = page.getByRole('dialog', { name: 'Record a baptism' })
  await dialog.getByLabel('Place').fill('Mto Themi')
  await dialog.getByLabel('Officiating pastor').fill('Mch. Laizer')
  await dialog.getByRole('button', { name: 'Record' }).click()
  await expect(page.getByRole('heading', { name: /^Baptism of / })).toBeVisible()
  await expect(page.getByText('Nobody added yet.')).toBeVisible()

  await page.getByRole('button', { name: 'Add a person baptized' }).click()
  const add = page.getByRole('dialog', { name: 'Add a person baptized' })
  await add.getByLabel('First name').fill('Daudi')
  await add.getByLabel('Surname').fill('Kimaro')
  await add.getByLabel('Gender').selectOption({ label: 'Male' })
  await add.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(add).toHaveCount(0)
  await expect(page.getByText(/^UB-\d{4}-0001$/)).toBeVisible()
  await expect(page.getByRole('heading', { name: '1 person baptized' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Certificate for Daudi Kimaro' })).toBeVisible()

  await page.getByRole('link', { name: 'Daudi Kimaro' }).click()
  await expect(page.getByRole('heading', { name: 'Daudi Kimaro' })).toBeVisible()
  const baptism = page.getByRole('heading', { name: 'Baptism', exact: true }).locator('..')
  await expect(baptism).toContainText('Mto Themi')
  await expect(baptism).toContainText(/UB-\d{4}-0001/)
  await expect(page.getByText('Mch. Laizer').first()).toBeVisible()

  // Once someone is recorded, only the notes can be corrected.
  await page.getByRole('link', { name: /, Mto Themi$/ }).click()
  await page.getByRole('button', { name: 'Correct the details' }).click()
  const edit = page.getByRole('dialog', { name: 'Correct the details' })
  await expect(edit.getByLabel('Place')).toHaveCount(0)
  await edit.getByLabel('Notes').fill('Ubatizo wa Sabato')
  await edit.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Ubatizo wa Sabato')).toBeVisible()
})

test('the pastor reads the year’s baptisms without changing them', async ({ page }) => {
  await signIn(page, 'pastor')
  await openMenu(page, 'Baptisms')
  await expect(page.getByTestId('baptism-total')).toHaveText('1 person baptized in this period')
  await expect(page.getByRole('cell', { name: 'Mto Themi' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Record a baptism' })).toHaveCount(0)
  await page.getByRole('cell', { name: 'Mto Themi' }).locator('..').getByRole('link').click()
  await expect(page.getByText(/^UB-\d{4}-0001$/)).toBeVisible()
  await expect(page.getByRole('button', { name: /Add a person|Correct|Certificate/ })).toHaveCount(
    0,
  )
})
