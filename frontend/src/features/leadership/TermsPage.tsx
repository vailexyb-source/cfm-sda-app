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
import { formatDate } from '../../lib/format'
import { useCreateTerm, useTerms } from './api'
import { TermStatusPill } from './parts'

/** Uongozi: the yearly leadership terms (BR-DEP-02). */
export function TermsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const canManage = useCan('leadership.manage')
  const terms = useTerms()
  const [creating, setCreating] = useState(false)

  return (
    <>
      <PageHeader
        title={t('leadership.title')}
        subtitle={t('leadership.explain')}
        actions={
          canManage && <Button onClick={() => setCreating(true)}>{t('leadership.newTerm')}</Button>
        }
      />
      {creating && <NewTermDialog onClose={() => setCreating(false)} />}
      {terms.isError && <Alert tone="error">{errorMessage(terms.error)}</Alert>}
      {terms.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('leadership.term')}</th>
                <th className="px-3 py-2">{t('leadership.status')}</th>
                <th className="px-3 py-2">{t('leadership.dates')}</th>
                <th className="px-3 py-2">{t('leadership.electionDate')}</th>
                <th className="px-3 py-2 text-right">{t('leadership.leaders')}</th>
              </tr>
            </thead>
            <tbody>
              {terms.data.map((term) => (
                <tr key={term.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">
                    <Link
                      to={`/leadership/${term.id}`}
                      className="text-brand-700 font-medium underline"
                    >
                      {t('leadership.termName', { year: term.term_year })}
                    </Link>
                  </td>
                  <td className="px-3 py-2">
                    <TermStatusPill status={term.status} />
                  </td>
                  <td className="px-3 py-2">
                    {formatDate(term.start_date)} – {formatDate(term.end_date)}
                  </td>
                  <td className="px-3 py-2">{formatDate(term.election_date)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{term.active_appointments}</td>
                </tr>
              ))}
              {terms.data.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                    {t('leadership.noTerms')}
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

function NewTermDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const create = useCreateTerm()
  const [form, setForm] = useState(() => {
    const next = new Date().getFullYear() + 1
    return { year: String(next), start: `${next}-01-01`, end: `${next}-12-31`, election: '' }
  })
  const [problem, setProblem] = useState<string | null>(null)
  const set = (field: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [field]: e.target.value })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const year = Number(form.year)
    if (!Number.isInteger(year) || year < 2000 || year > 2100)
      return setProblem(t('budgets.yearInvalid'))
    if (!form.start || !form.end || form.end <= form.start)
      return setProblem(t('leadership.datesInvalid'))
    setProblem(null)
    try {
      const made = await create.mutateAsync({
        term_year: year,
        start_date: form.start,
        end_date: form.end,
        election_date: form.election || null,
        board_minute_ref: null,
      })
      onClose()
      void navigate(`/leadership/${made.id}`)
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('leadership.newTerm')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <TextField
          label={t('leadership.termYear')}
          inputMode="numeric"
          value={form.year}
          onChange={set('year')}
        />
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t('leadership.startDate')}
            type="date"
            value={form.start}
            onChange={set('start')}
          />
          <TextField
            label={t('leadership.endDate')}
            type="date"
            value={form.end}
            onChange={set('end')}
          />
        </div>
        <TextField
          label={t('leadership.electionDate')}
          type="date"
          value={form.election}
          onChange={set('election')}
        />
        {problem && <Alert tone="error">{problem}</Alert>}
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('leadership.createTerm')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
