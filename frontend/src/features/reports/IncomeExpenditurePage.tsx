import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { FilterBar, MonthPresets } from '../../components/ui/FilterBar'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import {
  downloadIncomeExpenditure,
  useIncomeExpenditure,
  type BudgetSection,
  type IncomeExpenditureReport,
} from './api'

/** Income & Expenditure vs Budget, year to date (BR-RPT-04, BRL-13). */
export function IncomeExpenditurePage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const [month, setMonth] = useState(() => todayIso().slice(0, 7))
  const report = useIncomeExpenditure(month)
  const [busy, setBusy] = useState<'pdf' | 'xlsx' | null>(null)
  const [downloadError, setDownloadError] = useState<unknown>(null)
  const data = report.data

  async function download(format: 'pdf' | 'xlsx') {
    setBusy(format)
    setDownloadError(null)
    try {
      await downloadIncomeExpenditure(month, format)
    } catch (error) {
      setDownloadError(error)
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <PageHeader title={t('reports.ytd.title')} subtitle={t('reports.ytd.explain')} />
      <FilterBar
        columns="lg:grid-cols-[13rem]"
        footer={<MonthPresets value={month} onChange={setMonth} />}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={!data || busy !== null}
              onClick={() => void download('pdf')}
            >
              {busy === 'pdf' ? t('reports.preparing') : t('reports.downloadPdf')}
            </Button>
            <Button
              variant="secondary"
              disabled={!data || busy !== null}
              onClick={() => void download('xlsx')}
            >
              {busy === 'xlsx' ? t('reports.preparing') : t('reports.downloadExcel')}
            </Button>
          </>
        }
      >
        <TextField
          type="month"
          label={t('reports.month')}
          value={month}
          onChange={(e) => setMonth(e.target.value)}
        />
      </FilterBar>
      {downloadError !== null && <Alert tone="error">{errorMessage(downloadError)}</Alert>}
      {report.isError && <Alert tone="error">{errorMessage(report.error)}</Alert>}
      {report.isPending && month && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {data && (
        <div className="space-y-4">
          <p className="text-sm text-slate-700">
            {t('reports.ytd.period', {
              n: data.months_elapsed,
              year: data.fiscal_year,
              start: formatDate(data.fiscal_start),
              through: formatDate(data.through),
            })}
          </p>
          {data.budget ? (
            <p className="text-sm text-slate-700">
              <Link to={`/budgets/${data.budget.id}`} className="text-brand-700 hover:underline">
                {t('reports.ytd.budget', {
                  year: data.fiscal_year,
                  revision: data.budget.revision_no,
                })}
              </Link>
              {data.budget.board_minute_ref && ` · ${data.budget.board_minute_ref}`}
            </p>
          ) : (
            <Alert tone="warning">{t('reports.ytd.noBudget')}</Alert>
          )}
          <YtdTable report={data} />
          <Balance report={data} />
          <p className="text-xs text-slate-600">{t('reports.ytd.note')}</p>
        </div>
      )}
    </>
  )
}

const cell = 'px-3 py-1.5 text-right tabular-nums'
const bad = (value: string) => (Number(value) < 0 ? 'font-semibold text-red-700' : '')

function YtdTable({ report }: { report: IncomeExpenditureReport }) {
  const { t, i18n } = useTranslation()
  const english = i18n.language.startsWith('en')

  const section = (key: string, name: string, s: BudgetSection, tone: string) => [
    <tr key={`${key}-head`} className={tone}>
      <th scope="colgroup" colSpan={5} className="px-3 py-1.5 text-left font-semibold">
        {name}
      </th>
    </tr>,
    ...s.lines.map((line, i) => (
      <tr key={`${key}-${line.code ?? i}`} className="border-t border-slate-100">
        <th scope="row" className="px-3 py-1.5 text-left font-normal">
          {english ? line.name_en : line.name_sw}
        </th>
        <td className={cell}>{formatMoney(line.actual)}</td>
        <td className={cell}>{formatMoney(line.budget_annual)}</td>
        <td className={cell}>{formatMoney(line.budget_ytd)}</td>
        <td className={`${cell} ${bad(line.variance)}`}>{formatMoney(line.variance)}</td>
      </tr>
    )),
    <tr key={`${key}-sum`} className="border-t border-slate-300 font-semibold">
      <th scope="row" className="px-3 py-1.5 text-left">
        {t('reports.monthly.total')}
      </th>
      <td className={cell}>{formatMoney(s.actual)}</td>
      <td className={cell}>{formatMoney(s.budget_annual)}</td>
      <td className={cell}>{formatMoney(s.budget_ytd)}</td>
      <td className={`${cell} ${bad(s.variance)}`}>{formatMoney(s.variance)}</td>
    </tr>,
  ]

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-100 text-slate-700">
          <tr>
            <th className="px-3 py-2 text-left">{t('reports.monthly.item')}</th>
            <th className="px-3 py-2 text-right">{t('reports.ytd.actual')}</th>
            <th className="px-3 py-2 text-right">{t('reports.ytd.annual')}</th>
            <th className="px-3 py-2 text-right">{t('reports.ytd.toDate')}</th>
            <th className="px-3 py-2 text-right">{t('reports.ytd.variance')}</th>
          </tr>
        </thead>
        <tbody>
          {section('c', t('reports.ytd.conference'), report.conference, 'bg-sky-50')}
          {section('l', t('reports.ytd.local'), report.local, 'bg-amber-50')}
          {section('e', t('reports.ytd.expense'), report.expense, 'bg-slate-100')}
        </tbody>
      </table>
    </div>
  )
}

function Balance({ report }: { report: IncomeExpenditureReport }) {
  const { t } = useTranslation()
  const diff = report.reconciliation_difference
  return (
    <dl className="grid max-w-lg grid-cols-[1fr_auto] gap-x-6 gap-y-1 rounded-lg border border-slate-200 bg-white p-4 text-sm">
      <dt className="font-semibold">{t('reports.ytd.balance')}</dt>
      <dd className="text-right font-semibold tabular-nums">{formatMoney(report.balance)}</dd>
      <dt className="font-semibold">
        {t('reports.ytd.bank')}
        {report.bank_as_of && (
          <span className="block text-xs font-normal text-slate-600">
            {t('reports.ytd.bankAsOf', { date: formatDate(report.bank_as_of) })}
          </span>
        )}
      </dt>
      <dd className="text-right font-semibold tabular-nums">
        {report.bank_balance === null
          ? t('reports.ytd.bankNone')
          : formatMoney(report.bank_balance)}
      </dd>
      {diff !== null && (
        <>
          <dt>{t('reports.ytd.difference')}</dt>
          <dd
            className={`text-right tabular-nums ${Number(diff) !== 0 ? 'font-semibold text-red-700' : ''}`}
          >
            {formatMoney(diff)}
          </dd>
        </>
      )}
      {report.bank_missing > 0 && (
        <dd className="col-span-2 text-xs text-amber-800">
          {t('reports.ytd.bankMissing', { count: report.bank_missing })}
        </dd>
      )}
    </dl>
  )
}
