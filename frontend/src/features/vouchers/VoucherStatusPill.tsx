import { useEnumLabel } from '../members/labels'
import type { VoucherStatus } from './api'

const TONES: Record<VoucherStatus, string> = {
  DRAFT: 'bg-sky-100 text-sky-800',
  APPROVED: 'bg-indigo-100 text-indigo-800',
  POSTED: 'bg-green-100 text-green-800',
  VOID: 'bg-slate-200 text-slate-700 line-through',
}

export function VoucherStatusPill({ status }: { status: VoucherStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONES[status]}`}>
      {label('voucherStatus', status)}
    </span>
  )
}
