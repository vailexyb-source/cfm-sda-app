import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatDateTime, formatMoney, todayIso } from '../../lib/format'
import { useOpeningBalances, useSaveOpeningBalances, type OpeningBalances } from './api'

const AMOUNT = /^-?\d{1,12}(\.\d{1,2})?$/

/** G10: the go-live balances: local money in hand, Conference amounts still owed. */
export function OpeningBalancesPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const opening = useOpeningBalances()
  const [saved, setSaved] = useState(false)

  return (
    <>
      <PageHeader title={t('finance.opening.title')} subtitle={t('finance.opening.explain')} />
      {opening.isError && <Alert tone="error">{errorMessage(opening.error)}</Alert>}
      {opening.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {opening.data && (
        // Keyed by the saved state, so the form starts again from what the server holds.
        <OpeningForm
          key={`${opening.data.as_of_date}-${opening.data.updated_at}`}
          data={opening.data}
          onSaved={setSaved}
        />
      )}
      {saved && (
        <div className="mt-4">
          <Alert tone="success">{t('finance.opening.saved')}</Alert>
        </div>
      )}
    </>
  )
}

function OpeningForm({
  data,
  onSaved,
}: {
  data: OpeningBalances
  onSaved: (saved: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const save = useSaveOpeningBalances()
  const english = i18n.resolvedLanguage === 'en'
  const [day, setDay] = useState(data.as_of_date ?? '')
  const [amounts, setAmounts] = useState<Record<number, string>>(() =>
    Object.fromEntries(data.lines.map((l) => [l.fund_account_id, l.amount])),
  )
  const [checked, setChecked] = useState(false)

  const bad = (id: number) => {
    const value = (amounts[id] ?? '').trim()
    return value !== '' && !AMOUNT.test(value)
  }
  const total = (type: 'CONFERENCE' | 'LOCAL') =>
    data.lines
      .filter((l) => l.fund_type === type && !bad(l.fund_account_id))
      .reduce((sum, l) => sum + Number(amounts[l.fund_account_id] || 0), 0)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setChecked(true)
    onSaved(false)
    if (!day || data.lines.some((l) => bad(l.fund_account_id))) return
    try {
      await save.mutateAsync({
        as_of_date: day,
        lines: data.lines.map((l) => ({
          fund_account_id: l.fund_account_id,
          amount: (amounts[l.fund_account_id] ?? '').trim() || '0',
        })),
      })
      onSaved(true)
    } catch {
      // shown below from save.error
    }
  }

  const section = (type: 'CONFERENCE' | 'LOCAL') => {
    const lines = data.lines.filter((l) => l.fund_type === type)
    const title = t(type === 'LOCAL' ? 'finance.opening.local' : 'finance.opening.conference')
    return (
      <section aria-label={title} className="rounded-lg border border-slate-200 bg-white">
        <h2 className="border-b border-slate-200 px-3 py-2 font-semibold text-slate-800">
          {title}
        </h2>
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-700">
            <tr>
              <th className="px-3 py-2">{t('finance.opening.fund')}</th>
              <th className="px-3 py-2 text-right">
                {t(type === 'LOCAL' ? 'finance.opening.held' : 'finance.opening.owed')}
              </th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => {
              const name = english ? l.name_en : l.name_sw
              return (
                <tr key={l.fund_account_id} className="border-t border-slate-100">
                  <td className="px-3 py-1">
                    {name}
                    {!l.is_active && (
                      <span className="ml-2 text-xs text-slate-500">({t('common.inactive')})</span>
                    )}
                  </td>
                  <td className="w-48 px-3 py-1 text-right">
                    {data.editable ? (
                      <TextField
                        label={name}
                        hideLabel
                        inputMode="decimal"
                        className="text-right"
                        value={amounts[l.fund_account_id] ?? ''}
                        error={
                          checked && bad(l.fund_account_id)
                            ? t('finance.opening.badAmount')
                            : undefined
                        }
                        onChange={(e) =>
                          setAmounts((a) => ({ ...a, [l.fund_account_id]: e.target.value }))
                        }
                      />
                    ) : (
                      formatMoney(l.amount)
                    )}
                  </td>
                </tr>
              )
            })}
            <tr className="border-t border-slate-200 font-semibold">
              <td className="px-3 py-2">{t('finance.opening.total')}</td>
              <td className="px-3 py-2 text-right" data-testid={`opening-total-${type}`}>
                {formatMoney(total(type))}
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    )
  }

  return (
    <form className="space-y-4" onSubmit={submit} noValidate>
      {!data.as_of_date && !data.editable && <Alert tone="info">{t('finance.opening.none')}</Alert>}
      {data.as_of_date && !data.editable && (
        <Alert tone="info">
          {t('finance.opening.asOf', { date: formatDate(data.as_of_date) })}
        </Alert>
      )}
      {data.editable && (
        <div className="max-w-xs">
          <TextField
            label={t('finance.opening.day')}
            hint={t('finance.opening.dayHint')}
            type="date"
            max={todayIso()}
            value={day}
            error={checked && !day ? t('validation.required') : undefined}
            onChange={(e) => setDay(e.target.value)}
          />
        </div>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {section('LOCAL')}
        {section('CONFERENCE')}
      </div>
      {data.updated_at && (
        <p className="text-xs text-slate-500">
          {t('finance.opening.updated', {
            name: data.updated_by_name ?? '',
            when: formatDateTime(data.updated_at),
          })}
        </p>
      )}
      {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
      {data.editable && (
        <div className="space-y-2">
          <p className="text-sm text-slate-600">{t('finance.opening.lockNote')}</p>
          <Button type="submit" disabled={save.isPending}>
            {t('common.save')}
          </Button>
        </div>
      )}
    </form>
  )
}
