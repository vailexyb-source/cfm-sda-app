// Payment vouchers and the Matumizi register (step 13, BR-EXP-05..09, BR-RPT-03).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Voucher = Schemas['VoucherOut']
export type VoucherCreate = Schemas['VoucherCreate']
export type VoucherStatus = Schemas['VoucherStatus']
export type VoucherAction = Voucher['allowed'][number]
export type PaymentMethod = Schemas['PaymentMethod']
export type ExpenditureRegister = Schemas['ExpenditureRegister']

/** Who may open the vouchers screens. */
export const VOUCHER_READERS = [
  'vouchers.write',
  'vouchers.approve',
  'vouchers.post',
  'reports.financial',
] as const

/** Who may open the Matumizi register. */
export const REGISTER_READERS = ['reports.financial', 'vouchers.post'] as const

export const VOUCHER_STATUSES = ['DRAFT', 'APPROVED', 'POSTED', 'VOID'] as const
export const PAYMENT_METHODS = ['CASH', 'MOBILE_MONEY', 'BANK_TRANSFER', 'CHEQUE'] as const

export interface VoucherFilter {
  status: VoucherStatus | ''
  fromDate: string
  toDate: string
  page: number
}

export function useVouchers({ status, fromDate, toDate, page }: VoucherFilter) {
  return useQuery({
    queryKey: ['vouchers', status, fromDate, toDate, page],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/vouchers', {
          params: {
            query: {
              status: status || undefined,
              from_date: fromDate || undefined,
              to_date: toDate || undefined,
              page,
              page_size: 25,
            },
          },
        }),
      ),
  })
}

export function useVoucher(id: number) {
  return useQuery({
    queryKey: ['voucher', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/vouchers/{voucher_id}', { params: { path: { voucher_id: id } } })),
  })
}

export function useCreateVoucher() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: VoucherCreate) => unwrap(api.POST('/api/v1/vouchers', { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: ['vouchers'] }),
  })
}

export function useVoucherAction(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ action, reason }: { action: VoucherAction; reason?: string }) => {
      const path = { params: { path: { voucher_id: id } } }
      if (action === 'approve')
        return unwrap(api.POST('/api/v1/vouchers/{voucher_id}/approve', path))
      if (action === 'post') return unwrap(api.POST('/api/v1/vouchers/{voucher_id}/post', path))
      return unwrap(
        api.POST('/api/v1/vouchers/{voucher_id}/void', { ...path, body: { reason: reason ?? '' } }),
      )
    },
    onSuccess: (voucher) => {
      client.setQueryData(['voucher', id], voucher)
      // Voiding a request's voucher sends the request back; posting changes balances.
      return Promise.all([
        client.invalidateQueries({ queryKey: ['vouchers'] }),
        client.invalidateQueries({ queryKey: ['fund-request'] }),
        client.invalidateQueries({ queryKey: ['fund-requests'] }),
        client.invalidateQueries({ queryKey: ['reports', 'expenditure'] }),
      ])
    },
  })
}

export function useExpenditure(fromDate: string, toDate: string) {
  return useQuery({
    queryKey: ['reports', 'expenditure', fromDate, toDate],
    // The same path also serves the Excel file, so the generated type is a union.
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/v1/reports/expenditure', {
          params: { query: { from_date: fromDate, to_date: toDate } },
        }),
      )) as ExpenditureRegister,
    enabled: fromDate !== '' && toDate !== '' && fromDate <= toDate,
  })
}

/** Downloads the register as Excel (the server records the export). */
export async function downloadExpenditure(fromDate: string, toDate: string) {
  const blob = await unwrap(
    api.GET('/api/v1/reports/expenditure', {
      params: { query: { from_date: fromDate, to_date: toDate, format: 'xlsx' } },
      parseAs: 'blob',
    }),
  )
  const url = URL.createObjectURL(blob as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `matumizi-${fromDate}-${toDate}.xlsx`
  link.click()
  URL.revokeObjectURL(url)
}
