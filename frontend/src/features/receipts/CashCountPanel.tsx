import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatMoney } from '../../lib/format'
import { DENOMINATIONS, useCashCount, type BatchDetail } from './api'

/**
 * The cash in the bag, counted by note and coin. It is checked against the receipts
 * paid in cash; a difference must be explained when the batch is verified (BR-RCP-06).
 */
export function CashCountPanel({ batch, editable }: { batch: BatchDetail; editable: boolean }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const count = useCashCount(batch.id)
  const [pieces, setPieces] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      DENOMINATIONS.map((d) => [String(d), String(batch.count_details?.[String(d)] ?? '')]),
    ),
  )
  const [failure, setFailure] = useState<unknown>(null)
  const [dirty, setDirty] = useState(false)

  const valid = Object.values(pieces).every((v) => /^\d{0,6}$/.test(v.trim()))
  const counted = DENOMINATIONS.reduce((sum, d) => sum + d * Number(pieces[String(d)] || 0), 0)
  const cash = Number(batch.totals.cash)
  const recorded = batch.cash_counted === null ? null : Number(batch.cash_counted)
  const difference = batch.totals.difference === null ? null : Number(batch.totals.difference)

  const save = async () => {
    setFailure(null)
    try {
      await count.mutateAsync({
        count_details: Object.fromEntries(
          Object.entries(pieces)
            .filter(([, v]) => Number(v) > 0)
            .map(([d, v]) => [d, Number(v)]),
        ),
      })
      setDirty(false)
    } catch (error) {
      setFailure(error)
    }
  }

  return (
    <section aria-labelledby="cash" className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 id="cash" className="mb-3 font-semibold">
        {t('receipts.cashCount')}
      </h2>
      {editable && (
        <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {DENOMINATIONS.map((d) => (
            <label key={d} className="text-xs text-slate-700">
              {formatMoney(d).replace('.00', '')}
              <input
                value={pieces[String(d)]}
                inputMode="numeric"
                aria-label={t('receipts.piecesOf', { value: formatMoney(d).replace('.00', '') })}
                className="mt-0.5 block w-full rounded border border-slate-300 px-2 py-1 text-right tabular-nums"
                onChange={(e) => {
                  setPieces({ ...pieces, [String(d)]: e.target.value })
                  setDirty(true)
                }}
              />
            </label>
          ))}
        </div>
      )}
      <dl className="grid grid-cols-2 gap-y-1 text-sm">
        <dt>{t('receipts.cashReceipts')}</dt>
        <dd className="text-right tabular-nums">{formatMoney(cash)}</dd>
        <dt>{t('receipts.cashCounted')}</dt>
        <dd className="text-right tabular-nums" data-testid="cash-counted">
          {editable && dirty
            ? formatMoney(counted)
            : recorded === null
              ? t('receipts.notCounted')
              : formatMoney(recorded)}
        </dd>
        <dt className="font-semibold">{t('receipts.difference')}</dt>
        <dd
          data-testid="cash-difference"
          className={`text-right font-semibold tabular-nums ${
            difference ? 'text-red-700' : 'text-green-800'
          }`}
        >
          {difference === null || (editable && dirty) ? '—' : formatMoney(difference)}
        </dd>
      </dl>
      {editable && (
        <div className="mt-3 flex items-center gap-2">
          <Button
            variant="secondary"
            onClick={() => void save()}
            disabled={!valid || !dirty || count.isPending}
          >
            {count.isPending ? t('common.wait') : t('receipts.saveCount')}
          </Button>
          {!valid && <span className="text-xs text-red-700">{t('validation.number')}</span>}
        </div>
      )}
      {failure !== null && (
        <div className="mt-2">
          <Alert tone="error">{errorMessage(failure)}</Alert>
        </div>
      )}
    </section>
  )
}
