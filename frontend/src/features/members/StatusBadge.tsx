import type { MembershipStatus } from './api'
import { useEnumLabel } from './labels'

const TONES: Record<MembershipStatus, string> = {
  ACTIVE: 'bg-green-100 text-green-800',
  NON_MEMBER: 'bg-sky-100 text-sky-800',
  INACTIVE: 'bg-amber-100 text-amber-900',
  TRANSFERRED_OUT: 'bg-slate-200 text-slate-700',
  DECEASED: 'bg-slate-200 text-slate-700',
  REMOVED: 'bg-red-100 text-red-800',
}

export function StatusBadge({ status }: { status: MembershipStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONES[status]}`}>
      {label('status', status)}
    </span>
  )
}
