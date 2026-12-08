// Weekly receipt entry: batches, the grid, cash count and the batch workflow (step 7).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Batch = Schemas['BatchOut']
export type BatchDetail = Schemas['BatchDetail']
export type BatchStatus = Schemas['BatchStatus']
export type BatchType = Schemas['BatchType']
export type GiverType = Schemas['GiverType']
export type PaymentMethod = Schemas['PaymentMethod']
export type GridRow = Schemas['GridRow']
export type Receipt = Schemas['ReceiptOut']
export type GridCategory = Schemas['GridCategory']
export type Giver = Schemas['Giver']

export const BATCH_STATUSES = ['DRAFT', 'SUBMITTED', 'VERIFIED', 'POSTED', 'REJECTED'] as const
export const BATCH_TYPES = ['SABBATH', 'MIDWEEK', 'SPECIAL'] as const
export const GIVER_TYPES = ['MEMBER', 'HOUSEHOLD', 'VISITOR', 'ANONYMOUS'] as const
export const PAYMENT_METHODS = ['CASH', 'MOBILE_MONEY', 'BANK_TRANSFER', 'CHEQUE'] as const
/** Tanzanian shilling notes and coins, largest first, for the cash count. */
export const DENOMINATIONS = [10000, 5000, 2000, 1000, 500, 200, 100, 50] as const

/** Anyone who takes part in receipting or may see individual giving reads batches. */
export const RECEIPT_READERS = [
  'receipts.write',
  'receipts.verify',
  'receipts.post',
  'receipts.void',
  'giving.read',
] as const

export function useBatches(status: BatchStatus | '', page: number) {
  return useQuery({
    queryKey: ['batches', status, page],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/batches', {
          params: { query: { status: status || undefined, page, page_size: 25 } },
        }),
      ),
  })
}

export function useBatch(id: number) {
  return useQuery({
    queryKey: ['batch', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/batches/{batch_id}', { params: { path: { batch_id: id } } })),
  })
}

/** Every change to a batch answers with the whole batch: put it straight in the cache. */
function useBatchChange<T>(id: number, call: (body: T) => Promise<BatchDetail>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: call,
    onSuccess: (detail) => {
      client.setQueryData(['batch', id], detail)
      return client.invalidateQueries({ queryKey: ['batches'] })
    },
  })
}

export function useCreateBatch() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['BatchCreate']) => unwrap(api.POST('/api/v1/batches', { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: ['batches'] }),
  })
}

const path = (id: number) => ({ params: { path: { batch_id: id } } })

export function useSaveGrid(id: number) {
  return useBatchChange(id, (rows: GridRow[]) =>
    unwrap(api.PUT('/api/v1/batches/{batch_id}/receipts', { ...path(id), body: { rows } })),
  )
}

export function useCashCount(id: number) {
  return useBatchChange(id, (body: Schemas['CashCount']) =>
    unwrap(api.PUT('/api/v1/batches/{batch_id}/cash-count', { ...path(id), body })),
  )
}

export function useSubmit(id: number) {
  return useBatchChange(id, () => unwrap(api.POST('/api/v1/batches/{batch_id}/submit', path(id))))
}

export function useVerify(id: number) {
  return useBatchChange(id, (note: string | null) =>
    unwrap(api.POST('/api/v1/batches/{batch_id}/verify', { ...path(id), body: { note } })),
  )
}

export function useReject(id: number) {
  return useBatchChange(id, (reason: string) =>
    unwrap(api.POST('/api/v1/batches/{batch_id}/reject', { ...path(id), body: { reason } })),
  )
}

export function usePost(id: number) {
  return useBatchChange(id, () => unwrap(api.POST('/api/v1/batches/{batch_id}/post', path(id))))
}

export function useVoid(batchId: number) {
  return useBatchChange(batchId, ({ receiptId, reason }: { receiptId: number; reason: string }) =>
    unwrap(
      api.POST('/api/v1/receipts/{receipt_id}/void', {
        params: { path: { receipt_id: receiptId } },
        body: { reason },
      }),
    ),
  )
}

export function useGivers(q: string) {
  const query = q.trim()
  return useQuery({
    queryKey: ['givers', query],
    queryFn: () => unwrap(api.GET('/api/v1/receipts/givers', { params: { query: { q: query } } })),
    enabled: query.length >= 2,
    staleTime: 30_000,
  })
}
