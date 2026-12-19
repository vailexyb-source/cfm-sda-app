import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { DateRangeFields, FilterBar, RangePresets } from '../../components/ui/FilterBar'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, todayIso } from '../../lib/format'
import { useBaptismEvents, useCreateBaptismEvent } from './api'
import { eventGaps, type EventForm } from './eventForm'
import { EventFields } from './parts'

/** Ubatizo: baptisms by period (BR-BAP-01, BR-BAP-05). */
export function BaptismsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const canManage = useCan('baptisms.manage')
  const [period, setPeriod] = useState({ from: `${todayIso().slice(0, 4)}-01-01`, to: '' })
  const [creating, setCreating] = useState(false)
  const events = useBaptismEvents({
    date_from: period.from || undefined,
    date_to: period.to || undefined,
  })
  const total = events.data?.reduce((sum, e) => sum + e.baptized, 0) ?? 0

  return (
    <>
      <PageHeader
        title={t('baptisms.title')}
        subtitle={t('baptisms.explain')}
        actions={
          canManage && <Button onClick={() => setCreating(true)}>{t('baptisms.new')}</Button>
        }
      />
      {creating && <NewEventDialog onClose={() => setCreating(false)} />}
      <FilterBar
        columns="lg:grid-cols-[11rem_11rem_1fr]"
        footer={<RangePresets value={period} onChange={setPeriod} />}
      >
        <DateRangeFields
          value={period}
          onChange={setPeriod}
          fromLabel={t('baptisms.from')}
          toLabel={t('baptisms.to')}
        />
        {events.data && (
          <p
            className="bg-brand-50 text-brand-900 justify-self-start rounded-md px-3 py-2 text-sm font-medium"
            data-testid="baptism-total"
          >
            {t('baptisms.total', { count: total })}
          </p>
        )}
      </FilterBar>
      {events.isError && <Alert tone="error">{errorMessage(events.error)}</Alert>}
      {events.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('baptisms.date')}</th>
                <th className="px-3 py-2">{t('baptisms.location')}</th>
                <th className="px-3 py-2">{t('baptisms.pastor')}</th>
                <th className="px-3 py-2 text-right">{t('baptisms.baptized')}</th>
              </tr>
            </thead>
            <tbody>
              {events.data.map((e) => (
                <tr key={e.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">
                    <Link to={`/baptisms/${e.id}`} className="text-brand-700 font-medium underline">
                      {formatDate(e.event_date)}
                    </Link>
                  </td>
                  <td className="px-3 py-2">{e.location}</td>
                  <td className="px-3 py-2">{e.officiating_pastor}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{e.baptized}</td>
                </tr>
              ))}
              {events.data.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-3 py-6 text-center text-slate-500">
                    {t('baptisms.none')}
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

function NewEventDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const create = useCreateBaptismEvent()
  const [form, setForm] = useState<EventForm>({
    date: todayIso(),
    location: '',
    pastor: '',
    notes: '',
  })
  const [missing, setMissing] = useState<Set<string>>(new Set())

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = eventGaps(form)
    setMissing(gaps)
    if (gaps.size > 0) return
    try {
      const made = await create.mutateAsync({
        event_date: form.date,
        location: form.location.trim(),
        officiating_pastor: form.pastor.trim(),
        notes: form.notes.trim() || null,
      })
      onClose()
      void navigate(`/baptisms/${made.id}`)
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('baptisms.new')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <p className="text-sm text-slate-700">{t('baptisms.newHint')}</p>
        <EventFields form={form} setForm={setForm} missing={missing} />
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('baptisms.record')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
