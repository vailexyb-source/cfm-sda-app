import { useEnumLabel } from '../members/labels'
import type { RequestStatus } from './api'

const TONES: Record<RequestStatus, string> = {
  SUBMITTED: 'bg-sky-100 text-sky-800',
  DEPT_APPROVED: 'bg-indigo-100 text-indigo-800',
  FUNDS_CONFIRMED: 'bg-indigo-100 text-indigo-800',
  FUNDS_UNAVAILABLE: 'bg-amber-100 text-amber-900',
  APPROVED: 'bg-green-100 text-green-800',
  REJECTED: 'bg-red-100 text-red-800',
  DISBURSED: 'bg-green-100 text-green-800',
  RECEIVED: 'bg-green-100 text-green-800',
  RETIRED: 'bg-slate-200 text-slate-800',
  CANCELLED: 'bg-slate-200 text-slate-800',
}

export function RequestStatusPill({ status }: { status: RequestStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONES[status]}`}>
      {label('requestStatus', status)}
    </span>
  )
}
