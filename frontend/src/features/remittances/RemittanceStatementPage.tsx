import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useMonthName } from '../../hooks/useMonthName'
import { formatDate, formatMoney } from '../../lib/format'
import { downloadRemittanceStatement, useRemittanceStatement } from './api'

/** BR-RPT-07: what each month of a year owed the Conference and what was sent. */
export function RemittanceStatementPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const monthName = useMonthName()
  const english = i18n.resolvedLanguage === 'en'
  const [year, setYear] = useState(() => new Date().getFullYear())
  const report = useRemittanceStatement(year)
  const [failure, setFailure] = useState<unknown>(null)
  const [downloading, setDownloading] = useState(false)

  const download = async () => {
    setDownloading(true)
    setFailure(null)
    try {
      await downloadRemittanceStatement(year)
    } catch (error) {
      setFailure(error)
    } finally {
      setDownloading(false)
    }
  }

  return (
    <>
      <PageHeader
        title={t('remittanceStatement.title')}
        subtitle={t('remittanceStatement.explain')}
        actions={
          <>
            <div className="flex items-center gap-2" role="group" aria-label={t('periods.year')}>
              <Button variant="secondary" onClick={() => setYear(year - 1)}>
                ← {year - 1}
              </Button>
              <span className="px-2 font-semibold tabular-nums">{year}</span>
              <Button variant="secondary" onClick={() => setYear(year + 1)}>
                {year + 1} →
              </Button>
            </div>
            <Button
              variant="secondary"
              disabled={!report.data || downloading}
              onClick={() => void download()}
            >
              {downloading ? t('common.wait') : t('expenditure.excel')}
            </Button>
          </>
        }
      />
      {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
      {report.isError && <Alert tone="error">{errorMessage(report.error)}</Alert>}
      {report.data && (
        <div className="space-y-6">
          {Number(report.data.earlier_outstanding) !== 0 && (
            <Alert tone="warning">
              {t('remittanceStatement.earlier', {
                amount: formatMoney(report.data.earlier_outstanding),
              })}
            </Alert>
          )}
          <div className="grid gap-6 lg:grid-cols-2">
            <Table
              label={t('remittanceStatement.byMonth')}
              first={t('remittances.month')}
              rows={report.data.months.map((m) => ({
                key: m.month,
                name: monthName(year, m.month),
                ...m,
              }))}
              total={report.data}
            />
            <Table
              label={t('remittanceStatement.byFund')}
              first={t('remittances.fund')}
              rows={report.data.funds.map((f) => ({
                key: f.fund_account_id,
                name: english ? f.name_en : f.name_sw,
                ...f,
              }))}
              total={report.data}
            />
          </div>
          <section aria-label={t('remittanceStatement.list')}>
            <h2 className="mb-2 font-semibold">{t('remittanceStatement.list')}</h2>
            <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white text-sm">
              {report.data.remittances.map((r) => (
                <li
                  key={r.id}
                  className={`flex justify-between gap-4 px-3 py-2 ${r.status === 'VOID' ? 'text-slate-400 line-through' : ''}`}
                >
                  <span>
                    {formatDate(r.remittance_date)} · {monthName(r.period_year, r.period_month)}
                    {r.reference && ` · ${r.reference}`}
                  </span>
                  <span className="tabular-nums">{formatMoney(r.total_amount)}</span>
                </li>
              ))}
              {report.data.remittances.length === 0 && (
                <li className="px-3 py-4 text-center text-slate-500">{t('remittances.none')}</li>
              )}
            </ul>
          </section>
        </div>
      )}
    </>
  )
}

interface Row {
  key: number
  name: string
  owed: string
  remitted: string
  outstanding: string
}

function Table({
  label,
  first,
  rows,
  total,
}: {
  label: string
  first: string
  rows: Row[]
  total: { owed: string; remitted: string; outstanding: string }
}) {
  const { t } = useTranslation()
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm" aria-label={label}>
        <thead className="bg-slate-100 text-left text-slate-700">
          <tr>
            <th className="px-3 py-2">{first}</th>
            <th className="px-3 py-2 text-right">{t('remittances.owed')}</th>
            <th className="px-3 py-2 text-right">{t('remittances.remitted')}</th>
            <th className="px-3 py-2 text-right">{t('remittances.outstanding')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-t border-slate-100">
              <td className="px-3 py-1.5 capitalize">{r.name}</td>
              <td className="px-3 py-1.5 text-right tabular-nums">{formatMoney(r.owed)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums">{formatMoney(r.remitted)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums">{formatMoney(r.outstanding)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="border-t border-slate-300 font-semibold">
          <tr>
            <th scope="row" className="px-3 py-2 text-left">
              {t('remittances.total')}
            </th>
            <td className="px-3 py-2 text-right tabular-nums">{formatMoney(total.owed)}</td>
            <td className="px-3 py-2 text-right tabular-nums">{formatMoney(total.remitted)}</td>
            <td className="px-3 py-2 text-right tabular-nums">{formatMoney(total.outstanding)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
