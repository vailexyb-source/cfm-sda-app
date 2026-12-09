import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney } from '../../lib/format'
import { useBudgets, useCreateBudget } from './api'
import { BudgetStatusPill } from './BudgetStatusPill'

/** Bajeti: each year's budgets and their revisions. */
export function BudgetsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const canManage = useCan('budgets.manage')
  const budgets = useBudgets()
  const [creating, setCreating] = useState(false)

  return (
    <>
      <PageHeader
        title={t('budgets.title')}
        subtitle={t('budgets.explain')}
        actions={canManage && <Button onClick={() => setCreating(true)}>{t('budgets.new')}</Button>}
      />
      {creating && <NewBudgetDialog onClose={() => setCreating(false)} />}
      {budgets.isError && <Alert tone="error">{errorMessage(budgets.error)}</Alert>}
      {budgets.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('budgets.year')}</th>
                <th className="px-3 py-2">{t('budgets.revision')}</th>
                <th className="px-3 py-2">{t('budgets.status')}</th>
                <th className="px-3 py-2 text-right">{t('budgets.conferenceIncome')}</th>
                <th className="px-3 py-2 text-right">{t('budgets.localIncome')}</th>
                <th className="px-3 py-2 text-right">{t('budgets.expense')}</th>
                <th className="px-3 py-2">{t('budgets.approved')}</th>
              </tr>
            </thead>
            <tbody>
              {budgets.data.map((b) => (
                <tr key={b.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">
                    <Link to={`/budgets/${b.id}`} className="text-brand-700 font-medium underline">
                      {t('budgets.name', { year: b.fiscal_year })}
                    </Link>
                  </td>
                  <td className="px-3 py-2">{b.revision_no}</td>
                  <td className="px-3 py-2">
                    <BudgetStatusPill status={b.status} />
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {formatMoney(b.conference_income)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {formatMoney(b.local_income)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatMoney(b.expense)}</td>
                  <td className="px-3 py-2 text-xs">
                    {b.approved_by_name &&
                      `${b.approved_by_name} · ${formatDate(b.approved_at?.slice(0, 10))} · ${b.board_minute_ref}`}
                  </td>
                </tr>
              ))}
              {budgets.data.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                    {t('budgets.none')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

function NewBudgetDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const create = useCreateBudget()
  const [year, setYear] = useState(() => String(new Date().getFullYear() + 1))
  const [problem, setProblem] = useState<string | null>(null)
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const value = Number(year)
    if (!Number.isInteger(value) || value < 2000 || value > 2100)
      return setProblem(t('budgets.yearInvalid'))
    setProblem(null)
    try {
      const made = await create.mutateAsync(value)
      onClose()
      void navigate(`/budgets/${made.id}`)
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('budgets.new')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <TextField
          label={t('budgets.year')}
          hint={t('budgets.yearHint')}
          inputMode="numeric"
          value={year}
          error={problem ?? undefined}
          onChange={(e) => setYear(e.target.value)}
        />
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('budgets.create')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
