// Finance configuration: fund accounts, income categories, split proposals, bank accounts.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type FundAccount = Schemas['FundAccountOut']
export type IncomeCategory = Schemas['IncomeCategoryOut']
export type Rule = Schemas['RuleOut']
export type Proposal = Schemas['ProposalOut']
export type ProposalStatus = Schemas['ProposalStatus']
export type BankAccount = Schemas['BankAccountOut']
export type FundType = Schemas['FundType']

/** "58.00" → "58%", "12.50" → "12.5%". */
export function percent(value: string | number): string {
  return `${Number(value)}%`
}

export function useFundAccounts(includeInactive = false) {
  return useQuery({
    queryKey: ['fund-accounts', includeInactive],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/fund-accounts', {
          params: { query: { include_inactive: includeInactive } },
        }),
      ),
  })
}

export function useSaveFundAccount(id?: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['FundAccountCreate'] | Schemas['FundAccountUpdate']) =>
      id === undefined
        ? unwrap(api.POST('/api/v1/fund-accounts', { body: body as Schemas['FundAccountCreate'] }))
        : unwrap(
            api.PATCH('/api/v1/fund-accounts/{fund_id}', {
              params: { path: { fund_id: id } },
              body,
            }),
          ),
    onSuccess: () => client.invalidateQueries({ queryKey: ['fund-accounts'] }),
  })
}

export function useCategories(includeInactive = false) {
  return useQuery({
    queryKey: ['income-categories', includeInactive],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/income-categories', {
          params: { query: { include_inactive: includeInactive } },
        }),
      ),
  })
}

export function useSaveCategory(id?: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['IncomeCategoryCreate'] | Schemas['IncomeCategoryUpdate']) =>
      id === undefined
        ? unwrap(
            api.POST('/api/v1/income-categories', {
              body: body as Schemas['IncomeCategoryCreate'],
            }),
          )
        : unwrap(
            api.PATCH('/api/v1/income-categories/{category_id}', {
              params: { path: { category_id: id } },
              body,
            }),
          ),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['income-categories'] }),
        client.invalidateQueries({ queryKey: ['category-rules'] }),
      ]),
  })
}

export function useCategoryRules(id: number) {
  return useQuery({
    queryKey: ['category-rules', id],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/income-categories/{category_id}/allocation-rules', {
          params: { path: { category_id: id } },
        }),
      ),
  })
}

export function useProposals(status: ProposalStatus | null = 'PENDING') {
  return useQuery({
    queryKey: ['proposals', status],
    queryFn: () =>
      unwrap(api.GET('/api/v1/allocation-rule-proposals', { params: { query: { status } } })),
  })
}

/** Anything about splits changed: categories, their histories and proposal lists. */
function useInvalidateSplits() {
  const client = useQueryClient()
  return () =>
    Promise.all(
      ['income-categories', 'category-rules', 'proposals'].map((key) =>
        client.invalidateQueries({ queryKey: [key] }),
      ),
    )
}

export function usePropose(categoryId: number) {
  const invalidate = useInvalidateSplits()
  return useMutation({
    mutationFn: (body: Schemas['ProposalCreate']) =>
      unwrap(
        api.POST('/api/v1/income-categories/{category_id}/allocation-rule-proposals', {
          params: { path: { category_id: categoryId } },
          body,
        }),
      ),
    onSuccess: invalidate,
  })
}

export type Decision = 'approve' | 'reject' | 'cancel'

export function useDecide(proposalId: number) {
  const invalidate = useInvalidateSplits()
  return useMutation({
    mutationFn: ({ decision, note }: { decision: Decision; note: string | null }) => {
      const params = { path: { proposal_id: proposalId } }
      if (decision === 'approve') {
        return unwrap(
          api.POST('/api/v1/allocation-rule-proposals/{proposal_id}/approve', {
            params,
            body: { note },
          }),
        )
      }
      if (decision === 'reject') {
        return unwrap(
          api.POST('/api/v1/allocation-rule-proposals/{proposal_id}/reject', {
            params,
            body: { note: note ?? '' },
          }),
        )
      }
      return unwrap(
        api.POST('/api/v1/allocation-rule-proposals/{proposal_id}/cancel', {
          params,
          body: { note },
        }),
      )
    },
    onSuccess: invalidate,
  })
}

export function useBankAccounts(includeInactive = false) {
  return useQuery({
    queryKey: ['bank-accounts', includeInactive],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/bank-accounts', {
          params: { query: { include_inactive: includeInactive } },
        }),
      ),
  })
}

export function useSaveBankAccount(id?: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['BankAccountCreate'] | Schemas['BankAccountUpdate']) =>
      id === undefined
        ? unwrap(api.POST('/api/v1/bank-accounts', { body: body as Schemas['BankAccountCreate'] }))
        : unwrap(
            api.PATCH('/api/v1/bank-accounts/{account_id}', {
              params: { path: { account_id: id } },
              body,
            }),
          ),
    onSuccess: () => client.invalidateQueries({ queryKey: ['bank-accounts'] }),
  })
}

export type OpeningBalances = Schemas['OpeningBalancesOut']

/** G10: what each fund held at go-live. */
export function useOpeningBalances() {
  return useQuery({
    queryKey: ['opening-balances'],
    queryFn: () => unwrap(api.GET('/api/v1/opening-balances')),
  })
}

export function useSaveOpeningBalances() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['OpeningBalancesIn']) =>
      unwrap(api.PUT('/api/v1/opening-balances', { body })),
    onSuccess: (data) => client.setQueryData(['opening-balances'], data),
  })
}
