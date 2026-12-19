import { execFileSync } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { expect, test } from '@playwright/test'

import { BACKEND_DIR, PYTHON } from '../playwright.config.ts'
import { openMenu, signIn } from './support.ts'

/**
 * A Hazina workbook (made-up givers, built by the backend's test helper in the treasury's
 * layout) is uploaded, its wrongly typed week date corrected, and imported as a draft
 * batch that then goes through the usual checks.
 */
function workbook(): string {
  const file = join(mkdtempSync(join(tmpdir(), 'cfm-e2e-')), 'HAZINA majaribio.xlsx')
  const script = [
    'import sys',
    'from tests.hazina import Giver, WeekBlock, hazina',
    'week = WeekBlock("10/12/2024", [',
    '    Giver("SHEMASI MKUU", "E2E-IMP-1", {"SADAKA_PAMOJA": 8000}),',
    '    Giver("Mgeni Imani Majaribio", "E2E-IMP-2", {"ZAKA": 1500, "MAJENGO": 500}),',
    '])',
    'open(sys.argv[1], "wb").write(hazina(("DECEMBER", [week, WeekBlock("16/7/2016", [])])))',
  ].join('\n')
  execFileSync(PYTHON, ['-c', script, file], { cwd: BACKEND_DIR })
  return file
}

test('the treasurer imports a Hazina workbook as a draft batch', async ({ page }) => {
  await signIn(page, 'treasurer')
  await openMenu(page, 'Import workbooks')
  await page.getByLabel('Workbook file').setInputFiles(workbook())

  await expect(page.getByRole('heading', { name: 'HAZINA majaribio.xlsx' })).toBeVisible()
  await expect(page.getByText('1 empty week block was skipped.')).toBeVisible()
  await expect(page.getByText('The date is not a Sabbath')).toBeVisible()
  await expect(page.getByText('Written in the workbook: 10/12/2024')).toBeVisible()
  await expect(page.getByLabel('Who is SHEMASI MKUU')).toHaveValue('ANONYMOUS')
  await expect(page.getByLabel('Who is Mgeni Imani Majaribio')).toHaveValue('VISITOR')

  const date = page.getByLabel('Week date of DECEMBER, row 2')
  await date.fill('2024-12-07')
  await date.blur()
  await expect(page.getByText('The date is not a Sabbath')).toHaveCount(0)

  await page.getByRole('button', { name: 'Import', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Import' })
  await expect(dialog).toContainText('1 weeks with 2 receipts')
  await dialog.getByRole('button', { name: 'Import', exact: true }).click()
  await expect(page.getByText('Imported. Open each batch')).toBeVisible()

  await page.getByRole('link', { name: /^Batch \d+$/ }).click()
  await expect(page).toHaveURL(/\/receipts\/\d+$/)
  await expect(page.getByLabel('Receipt number, row 1')).toHaveValue('E2E-IMP-1')
  await expect(page.getByLabel('Giver, row 2')).toHaveValue('Mgeni Imani Majaribio')
  await expect(page.getByTestId('batch-total')).toHaveText('10,000.00')
})
