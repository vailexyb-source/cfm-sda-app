import { useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { TextField } from '../../components/ui/TextField'
import { formatDate } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { useActiveMemberSearch, type Appointment, type TermStatus } from './api'

const TERM_TONES: Record<TermStatus, string> = {
  DRAFT: 'bg-sky-100 text-sky-800',
  CURRENT: 'bg-green-100 text-green-800',
  CLOSED: 'bg-slate-200 text-slate-700',
}

export function TermStatusPill({ status }: { status: TermStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TERM_TONES[status]}`}>
      {label('termStatus', status)}
    </span>
  )
}

export interface ChosenMember {
  id: number
  name: string
  member_no: string
}

/** Type two letters of a name, number or phone; pick an active member from the list. */
export function MemberPicker({
  label,
  value,
  onChange,
  error,
}: {
  label: string
  value: ChosenMember | null
  onChange: (member: ChosenMember | null) => void
  error?: string
}) {
  const { t } = useTranslation()
  const listId = useId()
  const [text, setText] = useState('')
  const [query, setQuery] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), 250)
    return () => clearTimeout(timer)
  }, [text])
  const found = useActiveMemberSearch(query)

  if (value) {
    return (
      <div>
        <p className="text-sm font-medium text-slate-700">{label}</p>
        <p className="mt-1 flex items-center gap-3 text-sm">
          <span>
            {value.name} <span className="font-mono text-slate-500">{value.member_no}</span>
          </span>
          <button
            type="button"
            className="text-brand-700 text-xs underline"
            onClick={() => onChange(null)}
          >
            {t('leadership.changeMember')}
          </button>
        </p>
      </div>
    )
  }
  return (
    <div>
      <TextField
        label={label}
        hint={t('leadership.searchHint')}
        value={text}
        error={error}
        autoComplete="off"
        aria-controls={listId}
        onChange={(e) => setText(e.target.value)}
      />
      {query.length >= 2 && (
        <ul id={listId} aria-label={t('leadership.matches')} className="mt-1 space-y-1">
          {found.data?.items.map((m) => (
            <li key={m.id}>
              <button
                type="button"
                className="w-full rounded border border-slate-200 px-3 py-1.5 text-left text-sm hover:bg-slate-50"
                onClick={() => onChange({ id: m.id, name: m.full_name, member_no: m.member_no })}
              >
                {m.full_name}{' '}
                <span className="font-mono text-xs text-slate-500">{m.member_no}</span>
              </button>
            </li>
          ))}
          {found.data?.items.length === 0 && (
            <li className="text-sm text-slate-500">{t('leadership.noMatches')}</li>
          )}
        </ul>
      )}
    </div>
  )
}

/** "01/01/2027 – 31/12/2027 · Amejiuzulu: sababu" for an ended appointment. */
export function AppointmentDates({ a }: { a: Appointment }) {
  const label = useEnumLabel()
  const { t } = useTranslation()
  return (
    <span className="text-xs text-slate-600">
      {t('leadership.since', { date: formatDate(a.start_date) })}
      {a.end_date && ` – ${formatDate(a.end_date)}`}
      {a.status !== 'ACTIVE' && ` · ${label('appointmentStatus', a.status)}`}
      {a.end_reason && `: ${a.end_reason}`}
    </span>
  )
}
