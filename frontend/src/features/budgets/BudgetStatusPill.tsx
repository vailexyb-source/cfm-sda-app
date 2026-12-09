import { useEnumLabel } from '../members/labels'
import type { BudgetStatus } from './api'

const TONES: Record<BudgetStatus, string> = {
  DRAFT: 'bg-sky-100 text-sky-800',
  APPROVED: 'bg-green-100 text-green-800',
  SUPERSEDED: 'bg-slate-200 text-slate-700',
}

export function BudgetStatusPill({ status }: { status: BudgetStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONES[status]}`}>
      {label('budgetStatus', status)}
    </span>
  )
}
