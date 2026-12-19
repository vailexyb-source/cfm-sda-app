import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { FilterBar } from '../../components/ui/FilterBar'
import { Pagination } from '../../components/ui/Pagination'
import { ReasonDialog } from '../../components/ui/ReasonDialog'
import { Select } from '../../components/ui/Select'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney } from '../../lib/format'
import { FUND_TYPES, useEnumLabel, useEnumOptions } from '../members/labels'
import { useDeposits, useVoidDeposit, type Deposit, type FundType, type RecordStatus } from './api'
import { NewDepositDialog } from './NewDepositDialog'

const RECORD_STATUSES = ['ACTIVE', 'VOID'] as const

export function DepositsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const canManage = useCan('banking.manage')
  const [fundType, setFundType] = useState<FundType | ''>('')
  const [status, setStatus] = useState<RecordStatus | ''>('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const [voiding, setVoiding] = useState<Deposit | null>(null)
  const closeNew = useCallback(() => setCreating(false), [])
  const closeVoid = useCallback(() => setVoiding(null), [])
  const deposits = useDeposits({ fundType, status, page })
  const voidDeposit = useVoidDeposit()
  const fundOptions = useEnumOptions('fundType', FUND_TYPES)
  const statusOptions = useEnumOptions('recordStatus', RECORD_STATUSES)

  return (
    <>
      <PageHeader
        title={t('deposits.title')}
        subtitle={
          <>
            {t('deposits.explain')}{' '}
            <Link to="/banking" className="text-brand-700 hover:underline">
              {t('banking.title')}
            </Link>
          </>
        }
        actions={
          canManage && <Button onClick={() => setCreating(true)}>{t('deposits.new')}</Button>
        }
      />
      {creating && <NewDepositDialog onClose={closeNew} />}
      {voiding && (
        <ReasonDialog
          title={t('deposits.voidTitle')}
          intro={t('deposits.voidIntro', {
            amount: formatMoney(voiding.amount),
            account: voiding.bank_account_name,
          })}
          required
          action={t('receipts.void')}
          onConfirm={(reason) => voidDeposit.mutateAsync({ id: voiding.id, reason })}
          onClose={closeVoid}
        />
      )}
      <FilterBar columns="lg:grid-cols-4">
        <Select
          label={t('finance.fundType')}
          placeholder={t('common.all')}
          options={fundOptions}
          value={fundType}
          onChange={(e) => {
            setFundType(e.target.value as FundType | '')
            setPage(1)
          }}
        />
        <Select
          label={t('receipts.status')}
          placeholder={t('common.all')}
          options={statusOptions}
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as RecordStatus | '')
            setPage(1)
          }}
        />
      </FilterBar>
      {deposits.isError && <Alert tone="error">{errorMessage(deposits.error)}</Alert>}
      {deposits.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {deposits.data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('deposits.date')}</th>
                  <th className="px-3 py-2">{t('deposits.account')}</th>
                  <th className="px-3 py-2">{t('deposits.slip')}</th>
                  <th className="px-3 py-2">{t('deposits.batches')}</th>
                  <th className="px-3 py-2 text-right">{t('deposits.amount')}</th>
                  <th className="px-3 py-2">{t('deposits.recordedBy')}</th>
                  <th className="px-3 py-2">
                    <span className="sr-only">{t('receipts.void')}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {deposits.data.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-3 py-4 text-slate-600">
                      {t('deposits.none')}
                    </td>
                  </tr>
                )}
                {deposits.data.items.map((d) => {
                  const isVoid = d.status === 'VOID'
                  return (
                    <tr
                      key={d.id}
                      className={`border-t border-slate-100 align-top ${isVoid ? 'text-slate-500' : ''}`}
                    >
                      <td className="px-3 py-2">{formatDate(d.deposit_date)}</td>
                      <td className="px-3 py-2">
                        {d.bank_account_name}
                        <span className="block text-xs text-slate-600">
                          {label('fundType', d.fund_type)}
                        </span>
                      </td>
                      <td className="px-3 py-2">
                        {d.slip_no}
                        {d.deposited_by && (
                          <span className="block text-xs text-slate-600">{d.deposited_by}</span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        <ul>
                          {d.batches.map((b) => (
                            <li key={b.batch_id}>
                              <Link
                                to={`/receipts/${b.batch_id}`}
                                className="text-brand-700 hover:underline"
                              >
                                {formatDate(b.week_ending_date)}
                              </Link>{' '}
                              <span className="tabular-nums">{formatMoney(b.amount)}</span>
                            </li>
                          ))}
                        </ul>
                      </td>
                      <td
                        className={`px-3 py-2 text-right tabular-nums ${isVoid ? 'line-through' : ''}`}
                      >
                        {formatMoney(d.amount)}
                      </td>
                      <td className="px-3 py-2">{d.created_by_name}</td>
                      <td className="px-3 py-2">
                        {isVoid ? (
                          <span className="text-xs" title={d.void_reason ?? undefined}>
                            {t('deposits.voided', { name: d.voided_by_name })}
                            <span className="block">{d.void_reason}</span>
                          </span>
                        ) : (
                          canManage && (
                            <Button variant="link" onClick={() => setVoiding(d)}>
                              {t('receipts.void')}
                            </Button>
                          )
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageSize={deposits.data.page_size}
            total={deposits.data.total}
            onPage={setPage}
          />
        </>
      )}
    </>
  )
}
