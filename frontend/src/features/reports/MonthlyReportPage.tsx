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
import { useEnumLabel } from '../members/labels'
import { StatusPill } from '../receipts/StatusPill'
import {
  downloadMonthlyReport,
  useMonthlyReport,
  type FundSection,
  type MonthlyReport,
} from './api'

/** The previous month: the report is usually made after the month ends. */
function lastMonth(): string {
  const [y, m] = todayIso().split('-').map(Number)
  return m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, '0')}`
}

/** Taarifa ya Mwezi (BR-RPT-02): trust and local funds by week, banked, difference. */
export function MonthlyReportPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const [month, setMonth] = useState(lastMonth)
  const report = useMonthlyReport(month)
  const [busy, setBusy] = useState<'pdf' | 'xlsx' | null>(null)
  const [downloadError, setDownloadError] = useState<unknown>(null)
  const data = report.data

  async function download(format: 'pdf' | 'xlsx') {
    setBusy(format)
    setDownloadError(null)
    try {
      await downloadMonthlyReport(month, format)
    } catch (error) {
      setDownloadError(error)
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <PageHeader title={t('reports.monthly.title')} subtitle={t('reports.monthly.explain')} />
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
            {t('reports.monthly.church', {
              church: data.church_name,
              district: data.district_name ?? '—',
            })}
          </p>
          {data.pending_batches.length > 0 && <Pending report={data} />}
          <ReportTable report={data} />
          <p className="text-xs text-slate-600">{t('reports.monthly.postedOnly')}</p>
        </div>
      )}
    </>
  )
}

function Pending({ report }: { report: MonthlyReport }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  return (
    <Alert tone="warning">
      <p className="font-semibold">{t('reports.monthly.pending')}</p>
      <ul className="mt-1 space-y-1">
        {report.pending_batches.map((b) => (
          <li key={b.batch_id}>
            <Link to={`/receipts/${b.batch_id}`} className="text-brand-700 hover:underline">
              {formatDate(b.week_ending_date)}
            </Link>{' '}
            {b.description ?? label('batchType', b.batch_type)} <StatusPill status={b.status} />
          </li>
        ))}
      </ul>
    </Alert>
  )
}

function ReportTable({ report }: { report: MonthlyReport }) {
  const { t, i18n } = useTranslation()
  const english = i18n.language.startsWith('en')
  const columns = report.weeks.length + 2
  const money = (value: string, extra = '') => (
    <td className={`px-3 py-1.5 text-right tabular-nums ${extra}`}>{formatMoney(value)}</td>
  )
  const off = (value: string) => (Number(value) !== 0 ? 'font-semibold text-red-700' : '')

  const section = (name: string, s: FundSection, tone: string) => [
    <tr key={`${s.fund_type}-head`} className={tone}>
      <th scope="colgroup" colSpan={columns} className="px-3 py-1.5 text-left font-semibold">
        {name}
      </th>
    </tr>,
    ...s.lines.map((line) => (
      <tr key={line.fund_account_id} className="border-t border-slate-100">
        <th scope="row" className="px-3 py-1.5 text-left font-normal">
          {english ? line.name_en : line.name_sw}
        </th>
        {line.weeks.map((w, i) => (
          <td key={i} className="px-3 py-1.5 text-right tabular-nums">
            {formatMoney(w)}
          </td>
        ))}
        {money(line.total, 'font-semibold')}
      </tr>
    )),
    <tr key={`${s.fund_type}-sum`} className="border-t border-slate-300 font-semibold">
      <th scope="row" className="px-3 py-1.5 text-left">
        {t('reports.monthly.total')}
      </th>
      {s.collected.map((v, i) => (
        <td key={i} className="px-3 py-1.5 text-right tabular-nums">
          {formatMoney(v)}
        </td>
      ))}
      {money(s.collected_total)}
    </tr>,
    <tr key={`${s.fund_type}-bank`} className="border-t border-slate-100">
      <th scope="row" className="px-3 py-1.5 text-left font-normal">
        {t('reports.monthly.banked')}
      </th>
      {s.banked.map((v, i) => (
        <td key={i} className="px-3 py-1.5 text-right tabular-nums">
          {formatMoney(v)}
        </td>
      ))}
      {money(s.banked_total, 'font-semibold')}
    </tr>,
    <tr key={`${s.fund_type}-diff`} className="border-t border-slate-100">
      <th scope="row" className="px-3 py-1.5 text-left">
        {t('reports.monthly.difference')}
      </th>
      {s.difference.map((v, i) => (
        <td key={i} className={`px-3 py-1.5 text-right tabular-nums ${off(v)}`}>
          {formatMoney(v)}
        </td>
      ))}
      {money(s.difference_total, off(s.difference_total) || 'font-semibold')}
    </tr>,
  ]

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-100 text-slate-700">
          <tr>
            <th className="px-3 py-2 text-left">{t('reports.monthly.item')}</th>
            {report.weeks.map((w, i) => (
              <th key={w} className="px-3 py-2 text-right">
                {t('reports.monthly.week', { n: i + 1 })}
                <span className="block text-xs font-normal">{formatDate(w)}</span>
              </th>
            ))}
            <th className="px-3 py-2 text-right">{t('reports.monthly.total')}</th>
          </tr>
        </thead>
        <tbody>
          {section(t('banking.trust'), report.conference, 'bg-sky-50')}
          {section(t('banking.local'), report.local, 'bg-amber-50')}
        </tbody>
        <tfoot className="border-t-2 border-slate-400 bg-slate-50 font-semibold">
          <tr>
            <th scope="row" className="px-3 py-2 text-left">
              {t('reports.monthly.income')}
            </th>
            {report.income.map((v, i) => (
              <td key={i} className="px-3 py-2 text-right tabular-nums">
                {formatMoney(v)}
              </td>
            ))}
            {money(report.income_total)}
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
