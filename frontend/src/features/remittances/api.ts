// Conference remittances, the remittance statement and bank balances (step 14,
// BR-BNK-04, BR-BNK-05, BR-RPT-07).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Remittance = Schemas['RemittanceOut']
export type RemittanceCreate = Schemas['RemittanceCreate']
export type Outstanding = Schemas['Outstanding']
export type RemittanceStatement = Schemas['RemittanceStatement']
export type Reconciliation = Schemas['Reconciliation']
export type BalanceRecord = Schemas['BalanceRecord']

/** Those who record, and whole-church finance readers (a department-limited grant is not
 * enough: these are church totals). Used with `wholeChurch`. */
export const REMITTANCE_READERS = ['banking.manage', 'reports.financial'] as const

/** "2026-11" → [2026, 11] */
export function splitMonth(month: string): [number, number] {
  const [y, m] = month.split('-').map(Number)
  return [y, m]
}

export function useOutstanding(month: string) {
  const [year, m] = month ? splitMonth(month) : [0, 0]
  return useQuery({
    queryKey: ['remittances', 'outstanding', month],
    queryFn: () =>
      unwrap(api.GET('/api/v1/remittances/outstanding', { params: { query: { year, month: m } } })),
    enabled: month !== '',
  })
}

export function useRemittances(month: string) {
  const [year, m] = month ? splitMonth(month) : [0, 0]
  return useQuery({
    queryKey: ['remittances', 'list', month],
    queryFn: () =>
      unwrap(api.GET('/api/v1/remittances', { params: { query: { year, month: m } } })),
    enabled: month !== '',
  })
}

export function useCreateRemittance() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: RemittanceCreate) => unwrap(api.POST('/api/v1/remittances', { body })),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['remittances'] }),
        client.invalidateQueries({ queryKey: ['bank-balances'] }),
      ]),
  })
}

export function useVoidRemittance() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, reason }: { id: number; reason: string }) =>
      unwrap(
        api.POST('/api/v1/remittances/{remittance_id}/void', {
          params: { path: { remittance_id: id } },
          body: { reason },
        }),
      ),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['remittances'] }),
        client.invalidateQueries({ queryKey: ['bank-balances'] }),
      ]),
  })
}

export function useRemittanceStatement(year: number) {
  return useQuery({
    queryKey: ['remittances', 'statement', year],
    // The same path also serves the Excel file, so the generated type is a union.
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/v1/reports/remittance', { params: { query: { year } } }),
      )) as RemittanceStatement,
  })
}

export async function downloadRemittanceStatement(year: number) {
  const blob = await unwrap(
    api.GET('/api/v1/reports/remittance', {
      params: { query: { year, format: 'xlsx' } },
      parseAs: 'blob',
    }),
  )
  const url = URL.createObjectURL(blob as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `fedha-za-konferensi-${year}.xlsx`
  link.click()
  URL.revokeObjectURL(url)
}

export function useReconciliation(asOf: string) {
  return useQuery({
    queryKey: ['bank-balances', 'reconciliation', asOf],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/bank-balances/reconciliation', {
          params: { query: { as_of: asOf || undefined } },
        }),
      ),
  })
}

export function useBalances(page: number) {
  return useQuery({
    queryKey: ['bank-balances', 'list', page],
    queryFn: () =>
      unwrap(api.GET('/api/v1/bank-balances', { params: { query: { page, page_size: 20 } } })),
  })
}

export function useRecordBalance() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: BalanceRecord) => unwrap(api.POST('/api/v1/bank-balances', { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: ['bank-balances'] }),
  })
}
