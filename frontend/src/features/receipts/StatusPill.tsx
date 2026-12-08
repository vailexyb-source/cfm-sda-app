import { useEnumLabel } from '../members/labels'
import type { BatchStatus } from './api'

const TONES: Record<BatchStatus, string> = {
  DRAFT: 'bg-slate-200 text-slate-800',
  SUBMITTED: 'bg-sky-100 text-sky-800',
  VERIFIED: 'bg-indigo-100 text-indigo-800',
  POSTED: 'bg-green-100 text-green-800',
  REJECTED: 'bg-red-100 text-red-800',
}

export function StatusPill({ status }: { status: BatchStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONES[status]}`}>
      {label('batchStatus', status)}
    </span>
  )
}
