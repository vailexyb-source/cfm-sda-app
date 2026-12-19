import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { FilterBar, MonthPresets } from '../../components/ui/FilterBar'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { StatusPill } from '../receipts/StatusPill'
import { monthRange, useCollectedVsBanked, type Banking } from './api'

/** BR-BNK-03: collected, banked and the difference (Tofauti), trust and local apart. */
export function CollectedVsBankedPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const [month, setMonth] = useState(todayIso().slice(0, 7))
  const [from, to] = month ? monthRange(month) : ['', '']
  const report = useCollectedVsBanked(from, to)
  const data = report.data

  return (
    <>
      <PageHeader
        title={t('banking.title')}
        subtitle={
          <>
            {t('banking.explain')}{' '}
            <Link to="/deposits" className="text-brand-700 hover:underline">
              {t('deposits.title')}
            </Link>
          </>
        }
      />
      <FilterBar
        columns="lg:grid-cols-[13rem]"
        footer={<MonthPresets value={month} onChange={setMonth} />}
      >
        <TextField
          type="month"
          label={t('banking.month')}
          value={month}
          onChange={(e) => setMonth(e.target.value)}
        />
      </FilterBar>
      {report.isError && <Alert tone="error">{errorMessage(report.error)}</Alert>}
      {report.isPending && month && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {data && (
        <div className="space-y-6">
          <section>
            <h2 className="mb-2 text-lg font-semibold">{t('banking.byWeek')}</h2>
            <Table
              first={t('banking.week')}
              empty={t('banking.noBatches')}
              rows={data.weeks.map((w) => ({
                key: w.week_ending_date,
                head: formatDate(w.week_ending_date),
                conference: w.conference,
                local: w.local,
              }))}
              total={{ conference: data.conference, local: data.local }}
            />
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold">{t('banking.byBatch')}</h2>
            <Table
              first={t('banking.batch')}
              empty={t('banking.noBatches')}
              rows={data.batches.map((b) => ({
                key: String(b.batch_id),
                head: (
                  <>
                    <Link to={`/receipts/${b.batch_id}`} className="text-brand-700 hover:underline">
                      {formatDate(b.week_ending_date)}
                    </Link>{' '}
                    <span className="text-xs text-slate-600">
                      {b.description ?? label('batchType', b.batch_type)}
                    </span>{' '}
                    <StatusPill status={b.status} />
                  </>
                ),
                conference: b.conference,
                local: b.local,
              }))}
            />
          </section>
        </div>
      )}
    </>
  )
}

interface Row {
  key: string
  head: ReactNode
  conference: Banking
  local: Banking
}

function Table({
  first,
  empty,
  rows,
  total,
}: {
  first: string
  empty: string
  rows: Row[]
  total?: { conference: Banking; local: Banking }
}) {
  const { t } = useTranslation()
  const groups = [
    ['conference', t('banking.trust'), 'bg-sky-50'],
    ['local', t('banking.local'), 'bg-amber-50'],
  ] as const
  const cells = (row: { conference: Banking; local: Banking }) =>
    groups.map(([key, , tone]) => {
      const b = row[key]
      const off = Number(b.difference) !== 0
      return [
        <td key={`${key}c`} className={`px-3 py-2 text-right tabular-nums ${tone}`}>
          {formatMoney(b.collected)}
        </td>,
        <td key={`${key}b`} className={`px-3 py-2 text-right tabular-nums ${tone}`}>
          {formatMoney(b.banked)}
        </td>,
        <td
          key={`${key}d`}
          className={`px-3 py-2 text-right tabular-nums ${tone} ${off ? 'font-semibold text-red-700' : ''}`}
        >
          {formatMoney(b.difference)}
        </td>,
      ]
    })
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-100 text-slate-700">
          <tr>
            <th rowSpan={2} className="px-3 py-2 text-left">
              {first}
            </th>
            {groups.map(([key, name, tone]) => (
              <th key={key} colSpan={3} scope="colgroup" className={`px-3 py-1 ${tone}`}>
                {name}
              </th>
            ))}
          </tr>
          <tr>
            {groups.map(([key, , tone]) => [
              <th key={`${key}c`} className={`px-3 py-1 text-right ${tone}`}>
                {t('banking.collected')}
              </th>,
              <th key={`${key}b`} className={`px-3 py-1 text-right ${tone}`}>
                {t('banking.banked')}
              </th>,
              <th key={`${key}d`} className={`px-3 py-1 text-right ${tone}`}>
                {t('banking.difference')}
              </th>,
            ])}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={7} className="px-3 py-4 text-slate-600">
                {empty}
              </td>
            </tr>
          )}
          {rows.map((r) => (
            <tr key={r.key} className="border-t border-slate-100">
              <td className="px-3 py-2">{r.head}</td>
              {cells(r)}
            </tr>
          ))}
        </tbody>
        {total && rows.length > 0 && (
          <tfoot className="border-t-2 border-slate-300 font-semibold">
            <tr>
              <th scope="row" className="px-3 py-2 text-left">
                {t('banking.monthTotal')}
              </th>
              {cells(total)}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
}
