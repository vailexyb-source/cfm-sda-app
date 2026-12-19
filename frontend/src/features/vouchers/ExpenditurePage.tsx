import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { DateRangeFields, FilterBar, RangePresets } from '../../components/ui/FilterBar'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import { monthRange } from '../banking/api'
import { downloadExpenditure, useExpenditure } from './api'

/** Matumizi ya Kanisa Mahalia (BR-RPT-03): posted vouchers, with totals by department. */
export function ExpenditurePage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const [first, last] = monthRange(todayIso().slice(0, 7))
  const [fromDate, setFromDate] = useState(first)
  const [toDate, setToDate] = useState(last)
  const [failure, setFailure] = useState<unknown>(null)
  const [downloading, setDownloading] = useState(false)
  const report = useExpenditure(fromDate, toDate)
  const english = i18n.resolvedLanguage === 'en'

  const download = async () => {
    setDownloading(true)
    setFailure(null)
    try {
      await downloadExpenditure(fromDate, toDate)
    } catch (error) {
      setFailure(error)
    } finally {
      setDownloading(false)
    }
  }

  return (
    <>
      <PageHeader
        title={t('expenditure.title')}
        subtitle={t('expenditure.explain')}
        actions={
          <Button
            variant="secondary"
            disabled={!report.data || downloading}
            onClick={() => void download()}
          >
            {downloading ? t('common.wait') : t('expenditure.excel')}
          </Button>
        }
      />
      <FilterBar
        columns="lg:grid-cols-[11rem_11rem]"
        footer={
          <RangePresets
            value={{ from: fromDate, to: toDate }}
            onChange={(range) => {
              setFromDate(range.from)
              setToDate(range.to)
            }}
          />
        }
      >
        <DateRangeFields
          value={{ from: fromDate, to: toDate }}
          fromLabel={t('vouchers.from')}
          toLabel={t('vouchers.to')}
          onChange={(range) => {
            setFromDate(range.from)
            setToDate(range.to)
          }}
        />
      </FilterBar>
      {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
      {report.isError && <Alert tone="error">{errorMessage(report.error)}</Alert>}
      {report.isFetching && !report.data && (
        <p className="text-sm text-slate-600">{t('common.loading')}</p>
      )}
      {report.data && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white lg:col-span-2">
            <table className="min-w-full text-sm" aria-label={t('expenditure.title')}>
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('vouchers.date')}</th>
                  <th className="px-3 py-2">{t('vouchers.number')}</th>
                  <th className="px-3 py-2">{t('vouchers.department')}</th>
                  <th className="px-3 py-2">{t('vouchers.payee')}</th>
                  <th className="px-3 py-2">{t('vouchers.description')}</th>
                  <th className="px-3 py-2 text-right">{t('vouchers.amount')}</th>
                </tr>
              </thead>
              <tbody>
                {report.data.vouchers.map((v) => (
                  <tr key={v.id} className="border-t border-slate-100">
                    <td className="px-3 py-2">{formatDate(v.pv_date)}</td>
                    <td className="px-3 py-2">
                      <Link to={`/vouchers/${v.id}`} className="text-brand-700 font-mono underline">
                        {v.pv_no}
                      </Link>
                    </td>
                    <td className="px-3 py-2">
                      {english ? v.department_name_en : v.department_name_sw}
                    </td>
                    <td className="px-3 py-2">{v.payee}</td>
                    <td className="max-w-xs truncate px-3 py-2">{v.description}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatMoney(v.amount)}</td>
                  </tr>
                ))}
                {report.data.vouchers.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-3 py-6 text-center text-slate-500">
                      {t('expenditure.none')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <section
            className="rounded-lg border border-slate-200 bg-white p-4"
            aria-label={t('expenditure.byDepartment')}
          >
            <h2 className="mb-3 font-semibold">{t('expenditure.byDepartment')}</h2>
            <table className="w-full text-sm">
              <tbody>
                {report.data.by_department.map((d) => (
                  <tr key={d.department_id}>
                    <td className="py-1 pr-2">{english ? d.name_en : d.name_sw}</td>
                    <td className="py-1 text-right tabular-nums">{formatMoney(d.amount)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t border-slate-300 font-semibold">
                <tr>
                  <th scope="row" className="py-1 text-left">
                    {t('expenditure.total')}
                  </th>
                  <td className="py-1 text-right tabular-nums" data-testid="expenditure-total">
                    {formatMoney(report.data.total)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </section>
        </div>
      )}
    </>
  )
}
