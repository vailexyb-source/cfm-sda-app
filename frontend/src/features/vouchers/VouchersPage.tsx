import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { DateRangeFields, FilterBar, RangePresets } from '../../components/ui/FilterBar'
import { Pagination } from '../../components/ui/Pagination'
import { Select } from '../../components/ui/Select'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney } from '../../lib/format'
import { useEnumOptions } from '../members/labels'
import { VOUCHER_STATUSES, useVouchers, type VoucherStatus } from './api'
import { NewVoucherDialog } from './NewVoucherDialog'
import { VoucherStatusPill } from './VoucherStatusPill'

export function VouchersPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const canWrite = useCan('vouchers.write')
  const [status, setStatus] = useState<VoucherStatus | ''>('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const vouchers = useVouchers({ status, fromDate, toDate, page })
  const statusOptions = useEnumOptions('voucherStatus', VOUCHER_STATUSES)
  const english = i18n.resolvedLanguage === 'en'
  const closeNew = useCallback(() => setCreating(false), [])

  return (
    <>
      <PageHeader
        title={t('vouchers.title')}
        subtitle={t('vouchers.explain')}
        actions={canWrite && <Button onClick={() => setCreating(true)}>{t('vouchers.new')}</Button>}
      />
      {creating && (
        <NewVoucherDialog onClose={closeNew} onCreated={(id) => void navigate(`/vouchers/${id}`)} />
      )}
      <FilterBar
        columns="lg:grid-cols-[16rem_11rem_11rem]"
        footer={
          <RangePresets
            value={{ from: fromDate, to: toDate }}
            onChange={(range) => {
              setFromDate(range.from)
              setToDate(range.to)
              setPage(1)
            }}
          />
        }
      >
        <Select
          label={t('vouchers.status')}
          placeholder={t('common.all')}
          options={statusOptions}
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as VoucherStatus | '')
            setPage(1)
          }}
        />
        <DateRangeFields
          value={{ from: fromDate, to: toDate }}
          fromLabel={t('vouchers.from')}
          toLabel={t('vouchers.to')}
          onChange={(range) => {
            setFromDate(range.from)
            setToDate(range.to)
            setPage(1)
          }}
        />
      </FilterBar>
      {vouchers.isError && <Alert tone="error">{errorMessage(vouchers.error)}</Alert>}
      {vouchers.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {vouchers.data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('vouchers.number')}</th>
                  <th className="px-3 py-2">{t('vouchers.date')}</th>
                  <th className="px-3 py-2">{t('vouchers.department')}</th>
                  <th className="px-3 py-2">{t('vouchers.payee')}</th>
                  <th className="px-3 py-2">{t('vouchers.description')}</th>
                  <th className="px-3 py-2 text-right">{t('vouchers.amount')}</th>
                  <th className="px-3 py-2">{t('vouchers.status')}</th>
                </tr>
              </thead>
              <tbody>
                {vouchers.data.items.map((v) => (
                  <tr key={v.id} className="border-t border-slate-100">
                    <td className="px-3 py-2">
                      <Link to={`/vouchers/${v.id}`} className="text-brand-700 font-mono underline">
                        {v.pv_no}
                      </Link>
                    </td>
                    <td className="px-3 py-2">{formatDate(v.pv_date)}</td>
                    <td className="px-3 py-2">
                      {english ? v.department_name_en : v.department_name_sw}
                    </td>
                    <td className="px-3 py-2">{v.payee}</td>
                    <td className="max-w-xs truncate px-3 py-2">{v.description}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatMoney(v.amount)}</td>
                    <td className="px-3 py-2">
                      <VoucherStatusPill status={v.status} />
                    </td>
                  </tr>
                ))}
                {vouchers.data.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                      {t('vouchers.none')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageSize={vouchers.data.page_size}
            total={vouchers.data.total}
            onPage={setPage}
          />
        </>
      )}
    </>
  )
}
