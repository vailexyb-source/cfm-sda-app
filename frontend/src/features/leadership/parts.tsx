import { useTranslation } from 'react-i18next'

import { formatDate } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import type { Appointment, TermStatus } from './api'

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
