import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { FilterBar } from '../../components/ui/FilterBar'
import { Pagination } from '../../components/ui/Pagination'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import { useBankAccounts } from '../finance/api'
import { useEnumLabel } from '../members/labels'
import { useBalances, useRecordBalance, useReconciliation, type Reconciliation } from './api'

/** "-1,200.5" → "-1200.50", or null when it is not an amount (a balance may be negative). */
function signedAmount(text: string): string | null {
  const clean = text.replace(/[,\s]/g, '')
  if (!/^-?\d+(\.\d{1,2})?$/.test(clean)) return null
  return Number(clean).toFixed(2)
}

/** Salio Halisi Benki: statement balances against the books (BR-BNK-05). */
export function BankBalancesPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const canManage = useCan('banking.manage')
  const [asOf, setAsOf] = useState(todayIso())
  const [page, setPage] = useState(1)
  const reconciliation = useReconciliation(asOf)
  const balances = useBalances(page)

  return (
    <>
      <PageHeader title={t('bankBalances.title')} subtitle={t('bankBalances.explain')} />
      <FilterBar columns="lg:grid-cols-[13rem_auto]">
        <TextField
          type="date"
          label={t('bankBalances.asOf')}
          max={todayIso()}
          value={asOf}
          onChange={(e) => setAsOf(e.target.value)}
        />
        {asOf !== todayIso() && (
          <div className="lg:justify-self-start">
            <Button variant="secondary" onClick={() => setAsOf(todayIso())}>
              {t('filters.today')}
            </Button>
          </div>
        )}
      </FilterBar>
      {reconciliation.isError && <Alert tone="error">{errorMessage(reconciliation.error)}</Alert>}
      {reconciliation.data && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Side side={reconciliation.data.conference} />
          <Side side={reconciliation.data.local} />
        </div>
      )}
      {canManage && <RecordForm />}
      <h2 className="mt-8 mb-2 font-semibold">{t('bankBalances.recorded')}</h2>
      {balances.isError && <Alert tone="error">{errorMessage(balances.error)}</Alert>}
      {balances.data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm" aria-label={t('bankBalances.recorded')}>
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('bankBalances.date')}</th>
                  <th className="px-3 py-2">{t('bankBalances.account')}</th>
                  <th className="px-3 py-2 text-right">{t('bankBalances.balance')}</th>
                  <th className="px-3 py-2">{t('bankBalances.statementRef')}</th>
                  <th className="px-3 py-2">{t('bankBalances.recordedBy')}</th>
                </tr>
              </thead>
              <tbody>
                {balances.data.items.map((b) => (
                  <tr key={b.id} className="border-t border-slate-100">
                    <td className="px-3 py-2">{formatDate(b.as_of_date)}</td>
                    <td className="px-3 py-2">
                      {b.bank_account_name}
                      <span className="block text-xs text-slate-500">{b.institution}</span>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatMoney(b.balance)}</td>
                    <td className="px-3 py-2">{b.statement_ref ?? '—'}</td>
                    <td className="px-3 py-2">{b.created_by_name}</td>
                  </tr>
                ))}
                {balances.data.items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                      {t('bankBalances.none')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageSize={balances.data.page_size}
            total={balances.data.total}
            onPage={setPage}
          />
        </>
      )}
    </>
  )
}

function Side({ side }: { side: Reconciliation }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const name = label('fundType', side.fund_type)
  const differs = Number(side.difference) !== 0
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4" aria-label={name}>
      <h2 className="mb-3 font-semibold">{name}</h2>
      <table className="w-full text-sm">
        <tbody>
          {side.accounts.map((a) => (
            <tr key={a.bank_account_id}>
              <td className="py-1 pr-2">
                {a.name}
                <span className="block text-xs text-slate-500">
                  {a.as_of_date
                    ? t('bankBalances.on', { date: formatDate(a.as_of_date) })
                    : t('bankBalances.notRecorded')}
                </span>
              </td>
              <td className="py-1 text-right tabular-nums">
                {a.balance === null ? '—' : formatMoney(a.balance)}
              </td>
            </tr>
          ))}
          {side.accounts.length === 0 && (
            <tr>
              <td colSpan={2} className="py-1 text-slate-500">
                {t('bankBalances.noAccounts')}
              </td>
            </tr>
          )}
        </tbody>
        <tfoot className="border-t border-slate-300">
          <tr className="font-semibold">
            <th scope="row" className="py-1 text-left">
              {t('bankBalances.bank')}
            </th>
            <td className="py-1 text-right tabular-nums">{formatMoney(side.bank)}</td>
          </tr>
          <tr>
            <th scope="row" className="py-1 text-left font-normal">
              {t(`bankBalances.book_${side.fund_type}`)}
            </th>
            <td className="py-1 text-right tabular-nums">{formatMoney(side.book)}</td>
          </tr>
          <tr className={differs ? 'bg-amber-50 font-semibold text-amber-900' : ''}>
            <th scope="row" className="py-1 text-left">
              {t('bankBalances.difference')}
            </th>
            <td
              className="py-1 text-right tabular-nums"
              data-testid={`difference-${side.fund_type}`}
            >
              {formatMoney(side.difference)}
            </td>
          </tr>
        </tfoot>
      </table>
      {side.missing > 0 && (
        <p className="mt-2 text-xs text-amber-900">
          {t('bankBalances.missing', { count: side.missing })}
        </p>
      )}
      {differs && <p className="mt-2 text-xs text-slate-600">{t('bankBalances.differs')}</p>}
    </section>
  )
}

function RecordForm() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const accounts = useBankAccounts()
  const record = useRecordBalance()
  const [accountId, setAccountId] = useState('')
  const [date, setDate] = useState(todayIso())
  const [balance, setBalance] = useState('')
  const [reference, setReference] = useState('')
  const [problems, setProblems] = useState<Record<string, string>>({})
  const [done, setDone] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setDone(false)
    const found: Record<string, string> = {}
    if (!accountId) found.account = t('validation.required')
    if (!date) found.date = t('validation.required')
    else if (date > todayIso()) found.date = t('validation.future')
    const amount = signedAmount(balance)
    if (amount === null) found.balance = t('bankBalances.balanceInvalid')
    setProblems(found)
    if (Object.keys(found).length) return
    try {
      await record.mutateAsync({
        bank_account_id: Number(accountId),
        as_of_date: date,
        balance: amount!,
        statement_ref: reference.trim() || null,
      })
      setDone(true)
      setBalance('')
      setReference('')
    } catch {
      // shown below
    }
  }

  return (
    <form
      noValidate
      onSubmit={(e) => void submit(e)}
      className="mt-6 space-y-4 rounded-lg border border-slate-200 bg-white p-4"
      aria-label={t('bankBalances.record')}
    >
      <h2 className="font-semibold">{t('bankBalances.record')}</h2>
      <p className="text-xs text-slate-600">{t('bankBalances.recordExplain')}</p>
      <div className="grid gap-4 sm:grid-cols-4">
        <Select
          label={t('bankBalances.account')}
          placeholder={t('common.choose')}
          options={(accounts.data ?? []).map((a) => ({
            value: String(a.id),
            label: `${a.name} (${label('fundType', a.fund_type)})`,
          }))}
          value={accountId}
          error={problems.account}
          onChange={(e) => setAccountId(e.target.value)}
        />
        <TextField
          type="date"
          label={t('bankBalances.date')}
          max={todayIso()}
          value={date}
          error={problems.date}
          onChange={(e) => setDate(e.target.value)}
        />
        <TextField
          label={t('bankBalances.balanceTzs')}
          inputMode="decimal"
          value={balance}
          error={problems.balance}
          onChange={(e) => setBalance(e.target.value)}
        />
        <TextField
          label={t('bankBalances.statementRefOptional')}
          maxLength={60}
          value={reference}
          onChange={(e) => setReference(e.target.value)}
        />
      </div>
      {record.isError && <Alert tone="error">{errorMessage(record.error)}</Alert>}
      {done && <Alert tone="success">{t('bankBalances.saved')}</Alert>}
      <div className="flex justify-end">
        <Button type="submit" disabled={record.isPending}>
          {record.isPending ? t('common.wait') : t('bankBalances.save')}
        </Button>
      </div>
    </form>
  )
}
