import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import { useBankAccounts } from '../finance/api'
import { useEnumLabel } from '../members/labels'
import { fromCents, toCents, useCreateDeposit, useUnbanked, type BatchBanking } from './api'

/** Amount typed per batch; a batch is in the deposit while it is ticked. */
type Parts = Record<number, { on: boolean; amount: string }>

type Problem =
  'accountMissing' | 'noBatches' | 'badAmount' | 'tooMuch' | 'totalMismatch' | 'dateMissing'

export function NewDepositDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const accounts = useBankAccounts()
  const create = useCreateDeposit()
  const [accountId, setAccountId] = useState('')
  const [date, setDate] = useState(todayIso())
  const [slipTotal, setSlipTotal] = useState('')
  const [slipNo, setSlipNo] = useState('')
  const [depositedBy, setDepositedBy] = useState('')
  const [notes, setNotes] = useState('')
  const [parts, setParts] = useState<Parts>({})
  const [problem, setProblem] = useState<Problem | null>(null)
  const [failure, setFailure] = useState<unknown>(null)

  const account = accounts.data?.find((a) => String(a.id) === accountId) ?? null
  const fundType = account?.fund_type ?? null
  const unbanked = useUnbanked(fundType)
  const left = (b: BatchBanking) => (fundType === 'CONFERENCE' ? b.conference : b.local).difference

  const chosen = (unbanked.data ?? []).filter((b) => parts[b.batch_id]?.on)
  const cents = chosen.map((b) => toCents(parts[b.batch_id].amount))
  const sum = cents.reduce<number>((total, c) => total + (c ?? 0), 0)

  const toggle = (b: BatchBanking, on: boolean) =>
    setParts((p) => ({
      ...p,
      [b.batch_id]: { on, amount: p[b.batch_id]?.amount ?? fromCents(toCents(left(b)) ?? 0) },
    }))
  const setAmount = (batchId: number, amount: string) =>
    setParts((p) => ({ ...p, [batchId]: { on: true, amount } }))

  const check = (): Problem | null => {
    if (!account) return 'accountMissing'
    if (!date) return 'dateMissing'
    if (chosen.length === 0) return 'noBatches'
    if (cents.some((c) => c === null || c <= 0)) return 'badAmount'
    if (chosen.some((b, i) => (cents[i] ?? 0) > (toCents(left(b)) ?? 0))) return 'tooMuch'
    if (toCents(slipTotal) !== sum) return 'totalMismatch'
    return null
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setFailure(null)
    const found = check()
    setProblem(found)
    if (found || !account) return
    try {
      await create.mutateAsync({
        bank_account_id: account.id,
        deposit_date: date,
        amount: fromCents(sum),
        slip_no: slipNo.trim() || null,
        deposited_by: depositedBy.trim() || null,
        notes: notes.trim() || null,
        batches: chosen.map((b, i) => ({ batch_id: b.batch_id, amount: fromCents(cents[i] ?? 0) })),
      })
      onClose()
    } catch (error) {
      setFailure(error)
    }
  }

  const accountOptions = (accounts.data ?? []).map((a) => ({
    value: String(a.id),
    label: `${a.name} (${a.institution}) · ${label('fundType', a.fund_type)}`,
  }))

  return (
    <Dialog title={t('deposits.new')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <Select
          label={t('deposits.account')}
          placeholder={t('common.choose')}
          options={accountOptions}
          value={accountId}
          error={problem === 'accountMissing' ? t('validation.required') : undefined}
          onChange={(e) => {
            setAccountId(e.target.value)
            setParts({})
          }}
        />
        <div className="grid grid-cols-2 gap-4">
          <TextField
            type="date"
            max={todayIso()}
            label={t('deposits.date')}
            value={date}
            error={problem === 'dateMissing' ? t('validation.required') : undefined}
            onChange={(e) => setDate(e.target.value)}
          />
          <TextField
            label={t('deposits.slip')}
            maxLength={60}
            value={slipNo}
            onChange={(e) => setSlipNo(e.target.value)}
          />
        </div>
        <TextField
          label={t('deposits.depositedBy')}
          maxLength={150}
          value={depositedBy}
          onChange={(e) => setDepositedBy(e.target.value)}
        />

        {fundType && (
          <fieldset>
            <legend className="text-sm font-medium text-slate-700">
              {t('deposits.whichBatches', { fund: label('fundType', fundType) })}
            </legend>
            {unbanked.isError && <Alert tone="error">{errorMessage(unbanked.error)}</Alert>}
            {unbanked.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
            {unbanked.data?.length === 0 && (
              <p className="mt-1 text-sm text-slate-600">{t('deposits.nothingToBank')}</p>
            )}
            <ul className="mt-2 space-y-2">
              {unbanked.data?.map((b) => {
                const part = parts[b.batch_id]
                const name = formatDate(b.week_ending_date)
                return (
                  <li key={b.batch_id} className="flex flex-wrap items-center gap-3 text-sm">
                    <label className="flex min-w-48 items-center gap-2">
                      <input
                        type="checkbox"
                        checked={part?.on ?? false}
                        onChange={(e) => toggle(b, e.target.checked)}
                      />
                      <span>
                        {name}{' '}
                        <span className="text-xs text-slate-600">
                          {b.description ?? label('batchType', b.batch_type)}
                        </span>
                      </span>
                    </label>
                    <span className="text-xs text-slate-600">
                      {t('deposits.left', { amount: formatMoney(left(b)) })}
                    </span>
                    {part?.on && (
                      <input
                        aria-label={t('deposits.amountFor', { batch: name })}
                        inputMode="decimal"
                        className="w-32 rounded-md border border-slate-300 px-2 py-1 text-right tabular-nums"
                        value={part.amount}
                        onChange={(e) => setAmount(b.batch_id, e.target.value)}
                      />
                    )}
                  </li>
                )
              })}
            </ul>
            {problem === 'noBatches' && (
              <p className="mt-1 text-sm text-red-700">{t('deposits.problems.noBatches')}</p>
            )}
            {(problem === 'badAmount' || problem === 'tooMuch') && (
              <p className="mt-1 text-sm text-red-700">{t(`deposits.problems.${problem}`)}</p>
            )}
          </fieldset>
        )}

        <div className="grid grid-cols-2 items-end gap-4">
          <TextField
            label={t('deposits.slipTotal')}
            hint={t('deposits.slipTotalHint')}
            inputMode="decimal"
            value={slipTotal}
            error={problem === 'totalMismatch' ? t('deposits.problems.totalMismatch') : undefined}
            onChange={(e) => setSlipTotal(e.target.value)}
          />
          <p className="pb-2 text-sm">
            {t('deposits.batchesAddUp')}{' '}
            <strong className="tabular-nums">{formatMoney(fromCents(sum))}</strong>
          </p>
        </div>
        <TextField
          label={t('deposits.notes')}
          maxLength={500}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
        {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('deposits.save')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
