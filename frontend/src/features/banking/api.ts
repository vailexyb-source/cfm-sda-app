// Bank deposits and collected-vs-banked (step 8, BR-BNK-02/03).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Deposit = Schemas['DepositOut']
export type DepositCreate = Schemas['DepositCreate']
export type BatchBanking = Schemas['BatchBanking']
export type Banking = Schemas['Banking']
export type FundType = Schemas['FundType']
export type RecordStatus = Schemas['RecordStatus']

/** Lists and the collected-vs-banked view are open to those who may see giving. */
export const BANKING_READERS = ['banking.manage', 'giving.read'] as const

export interface DepositFilter {
  fundType: FundType | ''
  status: RecordStatus | ''
  page: number
}

export function useDeposits({ fundType, status, page }: DepositFilter) {
  return useQuery({
    queryKey: ['deposits', fundType, status, page],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/deposits', {
          params: {
            query: {
              fund_type: fundType || undefined,
              status: status || undefined,
              page,
              page_size: 25,
            },
          },
        }),
      ),
  })
}

export function useUnbanked(fundType: FundType | null) {
  return useQuery({
    queryKey: ['unbanked', fundType],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/deposits/unbanked', {
          params: { query: { fund_type: fundType as FundType } },
        }),
      ),
    enabled: fundType !== null,
  })
}

export function useCollectedVsBanked(fromDate: string, toDate: string) {
  return useQuery({
    queryKey: ['collected-vs-banked', fromDate, toDate],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/banking/collected-vs-banked', {
          params: { query: { from_date: fromDate, to_date: toDate } },
        }),
      ),
    enabled: fromDate !== '' && toDate !== '',
  })
}

function useBankingChange<T>(call: (body: T) => Promise<Deposit>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: call,
    onSuccess: () =>
      Promise.all(
        ['deposits', 'unbanked', 'collected-vs-banked'].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  })
}

export function useCreateDeposit() {
  return useBankingChange((body: DepositCreate) => unwrap(api.POST('/api/v1/deposits', { body })))
}

export function useVoidDeposit() {
  return useBankingChange(({ id, reason }: { id: number; reason: string }) =>
    unwrap(
      api.POST('/api/v1/deposits/{deposit_id}/void', {
        params: { path: { deposit_id: id } },
        body: { reason },
      }),
    ),
  )
}

/** First and last day of a month typed as YYYY-MM. */
export function monthRange(month: string): [string, string] {
  const [y, m] = month.split('-').map(Number)
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate()
  return [`${month}-01`, `${month}-${String(last).padStart(2, '0')}`]
}

/** "1,500.5" → cents as an integer, or null when it is not an amount. */
export function toCents(text: string): number | null {
  const clean = text.replace(/,/g, '').trim()
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null
  return Math.round(Number(clean) * 100)
}

export const fromCents = (cents: number) => (cents / 100).toFixed(2)
