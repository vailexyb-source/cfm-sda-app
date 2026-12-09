import { useCallback, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { ReasonDialog } from '../../components/ui/ReasonDialog'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useMonthName } from '../../hooks/useMonthName'
import { formatDateTime, formatMoney } from '../../lib/format'
import { useClosePeriod, usePeriods, useReopenPeriod, type Period } from './api'

export function PeriodsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const [year, setYear] = useState(() => new Date().getFullYear())
  const periods = usePeriods(year)
  const [closing, setClosing] = useState<Period | null>(null)
  const [reopening, setReopening] = useState<Period | null>(null)
  const reopen = useReopenPeriod()
  const monthName = useMonthName()
  const closeDialog = useCallback(() => setClosing(null), [])
  const closeReopen = useCallback(() => setReopening(null), [])

  return (
    <>
      <PageHeader
        title={t('periods.title')}
        subtitle={t('periods.explain')}
        actions={
          <div className="flex items-center gap-2" role="group" aria-label={t('periods.year')}>
            <Button variant="secondary" onClick={() => setYear(year - 1)}>
              ← {year - 1}
            </Button>
            <span className="px-2 text-lg font-semibold tabular-nums" aria-live="polite">
              {year}
            </span>
            <Button variant="secondary" onClick={() => setYear(year + 1)}>
              {year + 1} →
            </Button>
          </div>
        }
      />
      {periods.isError && <Alert tone="error">{errorMessage(periods.error)}</Alert>}
      {periods.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {periods.data && (
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
          {periods.data.map((p) => (
            <MonthRow
              key={p.month}
              period={p}
              name={monthName(p.year, p.month)}
              onClose={() => setClosing(p)}
              onReopen={() => setReopening(p)}
            />
          ))}
        </ul>
      )}
      {closing && (
        <CloseDialog
          period={closing}
          name={monthName(closing.year, closing.month)}
          onClose={closeDialog}
        />
      )}
      {reopening && (
        <ReasonDialog
          title={t('periods.reopenTitle', { month: monthName(reopening.year, reopening.month) })}
          intro={t('periods.reopenIntro')}
          required
          action={t('periods.reopen')}
          onConfirm={(reason) =>
            reopen.mutateAsync({ year: reopening.year, month: reopening.month, reason })
          }
          onClose={closeReopen}
        />
      )}
    </>
  )
}

function MonthRow({
  period: p,
  name,
  onClose,
  onReopen,
}: {
  period: Period
  name: string
  onClose: () => void
  onReopen: () => void
}) {
  const { t } = useTranslation()
  const canClose = useCan('periods.close')
  const canReopen = useCan('periods.reopen')
  const closed = p.status === 'CLOSED'
  const r = p.readiness
  const problems: ReactNode[] = []
  if (r && !r.ended) problems.push(t('periods.notEnded'))
  if (r && r.unposted_batches > 0)
    problems.push(
      <Link key="b" to="/receipts" className="text-brand-700 underline">
        {t('periods.unposted', { count: r.unposted_batches })}
      </Link>,
    )
  if (r && r.unposted_vouchers > 0)
    problems.push(
      <Link key="v" to="/vouchers" className="text-brand-700 underline">
        {t('periods.unpostedVouchers', { count: r.unposted_vouchers })}
      </Link>,
    )
  for (const [amount, fund] of [
    [r?.unbanked_conference, t('periods.trust')],
    [r?.unbanked_local, t('periods.local')],
  ] as const) {
    if (amount && Number(amount) !== 0)
      problems.push(
        <Link key={fund} to="/deposits" className="text-brand-700 underline">
          {t('periods.unbanked', { amount: formatMoney(amount), fund })}
        </Link>,
      )
  }

  return (
    <li className="flex flex-wrap items-start justify-between gap-3 px-4 py-3" aria-label={name}>
      <div className="min-w-48">
        <p className="font-medium capitalize">{name}</p>
        <p className="text-xs text-slate-600">
          {closed
            ? t('periods.closedBy', { name: p.closed_by_name, at: formatDateTime(p.closed_at) })
            : p.reopened_by_name
              ? t('periods.reopenedBy', {
                  name: p.reopened_by_name,
                  at: formatDateTime(p.reopened_at),
                  reason: p.reopen_reason,
                })
              : null}
        </p>
      </div>
      <div className="flex flex-1 flex-wrap items-center justify-end gap-3 text-sm">
        {r && problems.length > 0 && (
          <ul className="text-slate-700" aria-label={t('periods.stillToDo')}>
            {problems.map((problem, i) => (
              <li key={i}>{problem}</li>
            ))}
          </ul>
        )}
        {r?.ready && <span className="text-green-800">{t('periods.ready')}</span>}
        <span
          className={`rounded-full px-2 py-0.5 text-xs font-medium ${
            closed ? 'bg-slate-700 text-white' : 'bg-green-100 text-green-800'
          }`}
        >
          {t(closed ? 'periods.closed' : 'periods.open')}
        </span>
        {!closed && r?.ready && canClose && (
          <Button onClick={onClose} aria-label={t('periods.closeMonth', { month: name })}>
            {t('periods.close')}
          </Button>
        )}
        {closed && canReopen && (
          <Button
            variant="secondary"
            onClick={onReopen}
            aria-label={t('periods.reopenTitle', { month: name })}
          >
            {t('periods.reopen')}
          </Button>
        )}
      </div>
    </li>
  )
}

function CloseDialog({
  period,
  name,
  onClose,
}: {
  period: Period
  name: string
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const close = useClosePeriod()
  const confirm = async () => {
    try {
      await close.mutateAsync({ year: period.year, month: period.month })
      onClose()
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('periods.closeMonth', { month: name })} onClose={onClose}>
      <div className="space-y-4">
        <p className="text-sm text-slate-700">{t('periods.closeWarning')}</p>
        {close.isError && <Alert tone="error">{errorMessage(close.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={() => void confirm()} disabled={close.isPending}>
            {close.isPending ? t('common.wait') : t('periods.close')}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
