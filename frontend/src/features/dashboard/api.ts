// Dashboard (step 17, BR-RPT-12).
import { useQuery } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Dashboard = Schemas['Dashboard']
export type MonthTotals = Schemas['MonthTotals']
export type TodoKey = Schemas['Todo']['key']

export function useDashboard() {
  return useQuery({
    queryKey: ['dashboard'],
    queryFn: () => unwrap(api.GET('/api/v1/dashboard')),
  })
}

/** Where each kind of waiting work is done. */
export const TODO_LINKS: Record<TodoKey, string> = {
  requests: '/fund-requests',
  vouchers_approve: '/vouchers',
  vouchers_post: '/vouchers',
  batches_verify: '/receipts',
  batches_post: '/receipts',
  split_proposals: '/finance/proposals',
  budgets_approve: '/budgets',
  disposals_approve: '/asset-disposals',
  disposals_complete: '/asset-disposals',
}
