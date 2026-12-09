// Budgets: prepare, approve, revise and copy (step 15, BR-BUD-01..05).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Budget = Schemas['BudgetOut']
export type BudgetDetail = Schemas['BudgetDetail']
export type BudgetLineIn = Schemas['BudgetLineIn']
export type BudgetStatus = Schemas['BudgetStatus']

/** Who may open the budget screens (a department leader sees only their own line). */
export const BUDGET_READERS = ['budgets.manage', 'budgets.approve', 'reports.financial'] as const

export function useBudgets() {
  return useQuery({
    queryKey: ['budgets'],
    queryFn: () => unwrap(api.GET('/api/v1/budgets')),
  })
}

export function useBudget(id: number) {
  return useQuery({
    queryKey: ['budget', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/budgets/{budget_id}', { params: { path: { budget_id: id } } })),
  })
}

export function useCreateBudget() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (fiscalYear: number) =>
      unwrap(api.POST('/api/v1/budgets', { body: { fiscal_year: fiscalYear, notes: null } })),
    onSuccess: () => client.invalidateQueries({ queryKey: ['budgets'] }),
  })
}

export type BudgetChange =
  | { action: 'save'; lines: BudgetLineIn[]; notes: string | null }
  | { action: 'approve'; minute: string }
  | { action: 'revise' }
  | { action: 'copy'; source: 'budget' | 'actuals'; year: number }

export function useBudgetChange(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (change: BudgetChange) => {
      const path = { params: { path: { budget_id: id } } }
      switch (change.action) {
        case 'save':
          return unwrap(
            api.PUT('/api/v1/budgets/{budget_id}/lines', {
              ...path,
              body: { lines: change.lines, notes: change.notes },
            }),
          )
        case 'approve':
          return unwrap(
            api.POST('/api/v1/budgets/{budget_id}/approve', {
              ...path,
              body: { board_minute_ref: change.minute },
            }),
          )
        case 'revise':
          return unwrap(api.POST('/api/v1/budgets/{budget_id}/revise', path))
        case 'copy':
          return unwrap(
            api.POST('/api/v1/budgets/{budget_id}/copy-from/{year}', {
              params: {
                path: { budget_id: id, year: change.year },
                query: { source: change.source },
              },
            }),
          )
      }
    },
    onSuccess: (detail) => {
      client.setQueryData(['budget', detail.id], detail)
      return client.invalidateQueries({ queryKey: ['budgets'] })
    },
  })
}
