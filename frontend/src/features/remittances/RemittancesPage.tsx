import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { ReasonDialog } from '../../components/ui/ReasonDialog'
import { FilterBar, MonthPresets } from '../../components/ui/FilterBar'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useMonthName } from '../../hooks/useMonthName'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import { fromCents, toCents } from '../banking/api'
import { useBankAccounts } from '../finance/api'
import {
  splitMonth,
  useCreateRemittance,
  useOutstanding,
  useRemittances,
  useVoidRemittance,
  type Outstanding,
  type Remittance,
} from './api'

/** Last month, as yyyy-mm: a month's trust money is usually sent early the next month. */
function lastMonth(): string {
  const [y, m] = splitMonth(todayIso().slice(0, 7))
  return m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, '0')}`
}

/** Fedha za Konferensi: what a month owes, sending it, and what was sent (BR-BNK-04). */
export function RemittancesPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const monthName = useMonthName()
  const canManage = useCan('banking.manage')
  const [month, setMonth] = useState(lastMonth)
  const owed = useOutstanding(month)
  const sent = useRemittances(month)
  const [voiding, setVoiding] = useState<Remittance | null>(null)
  const [recorded, setRecorded] = useState('')
  const voidRemittance = useVoidRemittance()
  const [year, m] = month ? splitMonth(month) : [0, 0]

  return (
    <>
      <PageHeader
        title={t('remittances.title')}
        subtitle={t('remittances.explain')}
        actions={
          <Link to="/reports/remittance" className="text-brand-700 text-sm underline">
            {t('remittances.statementLink')}
          </Link>
        }
      />
      <FilterBar
        columns="lg:grid-cols-[13rem]"
        footer={
          <MonthPresets
            value={month}
            onChange={(next) => {
              setMonth(next)
              setRecorded('')
            }}
          />
        }
      >
        <TextField
          type="month"
          label={t('remittances.month')}
          max={todayIso().slice(0, 7)}
          value={month}
          onChange={(e) => {
            setMonth(e.target.value)
            setRecorded('')
          }}
        />
      </FilterBar>
      {owed.isError && <Alert tone="error">{errorMessage(owed.error)}</Alert>}
      {owed.data && (
        <>
          {Number(owed.data.earlier_outstanding) !== 0 && (
            <Alert tone="warning">
              {t('remittances.earlier', { amount: formatMoney(owed.data.earlier_outstanding) })}
            </Alert>
          )}
          {canManage ? (
            <>
              {recorded && <Alert tone="success">{recorded}</Alert>}
              {/* Fresh amounts after each remittance: what is still owed now. */}
              <RemitForm
                key={`${month}-${owed.data.remitted}`}
                owed={owed.data}
                title={monthName(year, m)}
                onRecorded={(r) =>
                  setRecorded(t('remittances.recorded', { amount: formatMoney(r.total_amount) }))
                }
              />
            </>
          ) : (
            <OwedTable owed={owed.data} />
          )}
        </>
      )}
      <h2 className="mt-8 mb-2 font-semibold">
        {t('remittances.sent', { month: month ? monthName(year, m) : '' })}
      </h2>
      {sent.isError && <Alert tone="error">{errorMessage(sent.error)}</Alert>}
      {sent.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm" aria-label={t('remittances.sentTable')}>
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('remittances.date')}</th>
                <th className="px-3 py-2">{t('remittances.reference')}</th>
                <th className="px-3 py-2">{t('remittances.funds')}</th>
                <th className="px-3 py-2 text-right">{t('remittances.amount')}</th>
                <th className="px-3 py-2">{t('remittances.recordedBy')}</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {sent.data.map((r) => (
                <tr
                  key={r.id}
                  className={`border-t border-slate-100 ${r.status === 'VOID' ? 'text-slate-400' : ''}`}
                >
                  <td className="px-3 py-2">{formatDate(r.remittance_date)}</td>
                  <td className="px-3 py-2">
                    {r.reference ?? '—'}
                    {r.bank_account_name && (
                      <span className="block text-xs text-slate-500">{r.bank_account_name}</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-xs">
                    {r.lines.map((l) => `${l.code} ${formatMoney(l.amount)}`).join(' · ')}
                  </td>
                  <td
                    className={`px-3 py-2 text-right tabular-nums ${r.status === 'VOID' ? 'line-through' : ''}`}
                  >
                    {formatMoney(r.total_amount)}
                  </td>
                  <td className="px-3 py-2">
                    {r.created_by_name}
                    {r.status === 'VOID' && (
                      <span className="block text-xs text-red-800">
                        {t('remittances.voided', { reason: r.void_reason })}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right">
                    {canManage && r.status === 'ACTIVE' && (
                      <Button variant="secondary" onClick={() => setVoiding(r)}>
                        {t('remittances.void')}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
              {sent.data.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-3 py-6 text-center text-slate-500">
                    {t('remittances.none')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {voiding && (
        <ReasonDialog
          title={t('remittances.voidTitle', { amount: formatMoney(voiding.total_amount) })}
          intro={t('remittances.voidIntro')}
          required
          action={t('remittances.void')}
          onConfirm={(reason) => voidRemittance.mutateAsync({ id: voiding.id, reason })}
          onClose={() => setVoiding(null)}
        />
      )}
    </>
  )
}

function OwedTable({ owed }: { owed: Outstanding }) {
  const { t, i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm" aria-label={t('remittances.owedTable')}>
        <thead className="bg-slate-100 text-left text-slate-700">
          <tr>
            <th className="px-3 py-2">{t('remittances.fund')}</th>
            <th className="px-3 py-2 text-right">{t('remittances.owed')}</th>
            <th className="px-3 py-2 text-right">{t('remittances.remitted')}</th>
            <th className="px-3 py-2 text-right">{t('remittances.outstanding')}</th>
          </tr>
        </thead>
        <tbody>
          {owed.funds.map((f) => (
            <tr key={f.fund_account_id} className="border-t border-slate-100">
              <td className="px-3 py-2">{english ? f.name_en : f.name_sw}</td>
              <td className="px-3 py-2 text-right tabular-nums">{formatMoney(f.owed)}</td>
              <td className="px-3 py-2 text-right tabular-nums">{formatMoney(f.remitted)}</td>
              <td className="px-3 py-2 text-right tabular-nums">{formatMoney(f.outstanding)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="border-t border-slate-300 font-semibold">
          <tr>
            <th scope="row" className="px-3 py-2 text-left">
              {t('remittances.total')}
            </th>
            <td className="px-3 py-2 text-right tabular-nums">{formatMoney(owed.owed)}</td>
            <td className="px-3 py-2 text-right tabular-nums">{formatMoney(owed.remitted)}</td>
            <td className="px-3 py-2 text-right tabular-nums" data-testid="month-outstanding">
              {formatMoney(owed.outstanding)}
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  )
}

/** The month's funds with an amount to send for each (what is still owed, to start). */
function RemitForm({
  owed,
  title,
  onRecorded,
}: {
  owed: Outstanding
  title: string
  onRecorded: (remittance: Remittance) => void
}) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const english = i18n.resolvedLanguage === 'en'
  const create = useCreateRemittance()
  const banks = useBankAccounts()
  const [amounts, setAmounts] = useState<Record<number, string>>(() =>
    Object.fromEntries(
      owed.funds.map((f) => [f.fund_account_id, Number(f.outstanding) > 0 ? f.outstanding : '']),
    ),
  )
  const [date, setDate] = useState(todayIso())
  const [reference, setReference] = useState('')
  const [bankId, setBankId] = useState('')
  const [problems, setProblems] = useState<Record<string, string>>({})

  const cents = Object.fromEntries(
    Object.entries(amounts).map(([id, text]) => [id, text.trim() ? toCents(text) : 0]),
  )
  const total = Object.values(cents).reduce<number>((sum, c) => sum + (c ?? 0), 0)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const found: Record<string, string> = {}
    for (const f of owed.funds) {
      const c = cents[f.fund_account_id]
      if (c === null || c < 0) found[f.fund_account_id] = t('requests.amountInvalid')
      else if (c > (toCents(f.outstanding) ?? 0))
        found[f.fund_account_id] = t('remittances.aboveOwed', {
          amount: formatMoney(f.outstanding),
        })
    }
    if (!date) found.date = t('validation.required')
    else if (date > todayIso()) found.date = t('validation.future')
    if (total <= 0 && Object.keys(found).length === 0) found.total = t('remittances.nothing')
    setProblems(found)
    if (Object.keys(found).length) return
    try {
      const made = await create.mutateAsync({
        period_year: owed.year,
        period_month: owed.month,
        remittance_date: date,
        reference: reference.trim() || null,
        bank_account_id: bankId ? Number(bankId) : null,
        total_amount: fromCents(total),
        notes: null,
        lines: owed.funds
          .filter((f) => (cents[f.fund_account_id] ?? 0) > 0)
          .map((f) => ({
            fund_account_id: f.fund_account_id,
            amount: fromCents(cents[f.fund_account_id]!),
          })),
      })
      onRecorded(made)
    } catch {
      // shown below
    }
  }

  return (
    <form
      noValidate
      onSubmit={(e) => void submit(e)}
      className="space-y-4 rounded-lg border border-slate-200 bg-white p-4"
      aria-label={t('remittances.send', { month: title })}
    >
      <h2 className="font-semibold">{t('remittances.send', { month: title })}</h2>
      <table className="min-w-full text-sm" aria-label={t('remittances.owedTable')}>
        <thead className="text-left text-slate-700">
          <tr>
            <th className="py-2 pr-2">{t('remittances.fund')}</th>
            <th className="px-2 py-2 text-right">{t('remittances.owed')}</th>
            <th className="px-2 py-2 text-right">{t('remittances.remitted')}</th>
            <th className="px-2 py-2 text-right">{t('remittances.outstanding')}</th>
            <th className="py-2 pl-2">{t('remittances.toSend')}</th>
          </tr>
        </thead>
        <tbody>
          {owed.funds.map((f) => {
            const name = english ? f.name_en : f.name_sw
            return (
              <tr key={f.fund_account_id} className="border-t border-slate-100 align-top">
                <td className="py-2 pr-2">{name}</td>
                <td className="px-2 py-2 text-right tabular-nums">{formatMoney(f.owed)}</td>
                <td className="px-2 py-2 text-right tabular-nums">{formatMoney(f.remitted)}</td>
                <td className="px-2 py-2 text-right tabular-nums">{formatMoney(f.outstanding)}</td>
                <td className="w-44 py-1 pl-2">
                  <TextField
                    label={t('remittances.toSendFor', { fund: name })}
                    hideLabel
                    inputMode="decimal"
                    value={amounts[f.fund_account_id] ?? ''}
                    error={problems[f.fund_account_id]}
                    onChange={(e) =>
                      setAmounts({ ...amounts, [f.fund_account_id]: e.target.value })
                    }
                  />
                </td>
              </tr>
            )
          })}
        </tbody>
        <tfoot className="border-t border-slate-300 font-semibold">
          <tr>
            <th scope="row" className="py-2 text-left">
              {t('remittances.total')}
            </th>
            <td className="px-2 py-2 text-right tabular-nums">{formatMoney(owed.owed)}</td>
            <td className="px-2 py-2 text-right tabular-nums">{formatMoney(owed.remitted)}</td>
            <td className="px-2 py-2 text-right tabular-nums" data-testid="month-outstanding">
              {formatMoney(owed.outstanding)}
            </td>
            <td className="py-2 pl-2 tabular-nums" data-testid="remit-total">
              {formatMoney(fromCents(total))}
            </td>
          </tr>
        </tfoot>
      </table>
      <div className="grid gap-4 sm:grid-cols-3">
        <TextField
          type="date"
          label={t('remittances.date')}
          max={todayIso()}
          value={date}
          error={problems.date}
          onChange={(e) => setDate(e.target.value)}
        />
        <TextField
          label={t('remittances.referenceOptional')}
          maxLength={60}
          value={reference}
          onChange={(e) => setReference(e.target.value)}
        />
        <Select
          label={t('remittances.fromAccount')}
          placeholder={t('common.none')}
          options={(banks.data ?? [])
            .filter((b) => b.fund_type === 'CONFERENCE')
            .map((b) => ({ value: String(b.id), label: b.name }))}
          value={bankId}
          onChange={(e) => setBankId(e.target.value)}
        />
      </div>
      {problems.total && <Alert tone="error">{problems.total}</Alert>}
      {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
      <div className="flex justify-end">
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? t('common.wait') : t('remittances.record')}
        </Button>
      </div>
    </form>
  )
}
