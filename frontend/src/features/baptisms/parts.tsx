import { useTranslation } from 'react-i18next'

import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { todayIso } from '../../lib/format'
import type { EventForm } from './eventForm'

/** The fields of an event, for a new one and for corrections. */
export function EventFields({
  form,
  setForm,
  missing,
  notesOnly = false,
}: {
  form: EventForm
  setForm: (form: EventForm) => void
  missing: Set<string>
  notesOnly?: boolean
}) {
  const { t } = useTranslation()
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)
  return (
    <>
      {!notesOnly && (
        <>
          <TextField
            label={t('baptisms.date')}
            type="date"
            max={todayIso()}
            value={form.date}
            error={need('date')}
            onChange={(e) => setForm({ ...form, date: e.target.value })}
          />
          <TextField
            label={t('baptisms.location')}
            maxLength={150}
            value={form.location}
            error={need('location')}
            onChange={(e) => setForm({ ...form, location: e.target.value })}
          />
          <TextField
            label={t('baptisms.pastor')}
            maxLength={150}
            value={form.pastor}
            error={need('pastor')}
            onChange={(e) => setForm({ ...form, pastor: e.target.value })}
          />
        </>
      )}
      <TextArea
        label={t('baptisms.notes')}
        maxLength={2000}
        value={form.notes}
        onChange={(e) => setForm({ ...form, notes: e.target.value })}
      />
    </>
  )
}
