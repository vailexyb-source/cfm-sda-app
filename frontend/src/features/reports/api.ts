// Reports (step 9): Taarifa ya Mwezi (BR-RPT-02).
import { useQuery } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type MonthlyReport = Schemas['MonthlyConferenceReport']
export type FundSection = Schemas['FundSection']

/** The report covers the whole church: a department-limited grant is not enough. */
export const FINANCIAL_REPORTS = 'reports.financial'

/** "2026-11" → [2026, 11] */
export function yearMonth(month: string): [number, number] {
  const [year, m] = month.split('-').map(Number)
  return [year, m]
}

export function useMonthlyReport(month: string) {
  const [year, m] = month ? yearMonth(month) : [0, 0]
  return useQuery({
    queryKey: ['reports', 'monthly-conference', month],
    // The same path also serves the PDF and Excel files, so the generated type is a union.
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/v1/reports/monthly-conference', {
          params: { query: { year, month: m } },
        }),
      )) as MonthlyReport,
    enabled: month !== '',
  })
}

/** Downloads the report as a PDF or Excel file (the server records the export). */
export async function downloadMonthlyReport(month: string, format: 'pdf' | 'xlsx') {
  const [year, m] = yearMonth(month)
  const blob = await unwrap(
    api.GET('/api/v1/reports/monthly-conference', {
      params: { query: { year, month: m, format } },
      parseAs: 'blob',
    }),
  )
  const url = URL.createObjectURL(blob as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `taarifa-ya-mwezi-${month}.${format}`
  link.click()
  URL.revokeObjectURL(url)
}

export type IncomeExpenditureReport = Schemas['IncomeExpenditureReport']
export type BudgetSection = Schemas['BudgetSection']

/** Income & Expenditure vs Budget, year to date (BR-RPT-04). */
export function useIncomeExpenditure(month: string) {
  const [year, m] = month ? yearMonth(month) : [0, 0]
  return useQuery({
    queryKey: ['reports', 'income-expenditure-budget', month],
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/v1/reports/income-expenditure-budget', {
          params: { query: { year, month: m } },
        }),
      )) as IncomeExpenditureReport,
    enabled: month !== '',
  })
}

export async function downloadIncomeExpenditure(month: string, format: 'pdf' | 'xlsx') {
  const [year, m] = yearMonth(month)
  const blob = await unwrap(
    api.GET('/api/v1/reports/income-expenditure-budget', {
      params: { query: { year, month: m, format } },
      parseAs: 'blob',
    }),
  )
  const url = URL.createObjectURL(blob as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `mapato-na-matumizi-${month}.${format}`
  link.click()
  URL.revokeObjectURL(url)
}
