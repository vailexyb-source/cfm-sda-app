// Fund requests: the Fomu ya Maombi ya Fedha approval chain (step 12, BR-EXP-01..04).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type FundRequest = Schemas['FundRequestOut']
export type FundRequestDetail = Schemas['FundRequestDetail']
export type FundRequestCreate = Schemas['FundRequestCreate']
export type RequestStatus = Schemas['RequestStatus']
export type RequestAction = FundRequestDetail['allowed'][number]

/** Who may open the requests screens (the server narrows what each one sees). */
export const REQUEST_READERS = [
  'requests.create',
  'requests.approve_dept',
  'requests.funds_check',
  'requests.approve_final',
  'vouchers.write',
  'vouchers.approve',
  'vouchers.post',
  'reports.financial',
] as const

export const REQUEST_STATUSES = [
  'SUBMITTED',
  'DEPT_APPROVED',
  'FUNDS_CONFIRMED',
  'FUNDS_UNAVAILABLE',
  'APPROVED',
  'REJECTED',
  'DISBURSED',
  'RECEIVED',
  'RETIRED',
  'CANCELLED',
] as const

export type RequestView = 'awaiting' | 'mine' | 'all'

export function useFundRequests(view: RequestView, status: RequestStatus | '', page: number) {
  return useQuery({
    queryKey: ['fund-requests', view, status, page],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/fund-requests', {
          params: {
            query: {
              awaiting: view === 'awaiting',
              mine: view === 'mine',
              status: status || undefined,
              page,
              page_size: 25,
            },
          },
        }),
      ),
  })
}

export function useFundRequest(id: number) {
  return useQuery({
    queryKey: ['fund-request', id],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/fund-requests/{request_id}', { params: { path: { request_id: id } } }),
      ),
  })
}

export function useCreateFundRequest() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: FundRequestCreate) => unwrap(api.POST('/api/v1/fund-requests', { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: ['fund-requests'] }),
  })
}

export type ActionBody =
  | { action: 'dept_approve' | 'cancel'; comment: string | null }
  | { action: 'dept_reject' | 'final_reject'; comment: string }
  | { action: 'funds_check'; available: boolean; comment: string | null }
  | { action: 'final_approve'; amount_approved: string; comment: string | null }
  | { action: 'disburse'; body: Schemas['Disburse'] }
  | { action: 'acknowledge'; body: Schemas['Acknowledge'] }
  | { action: 'retire'; body: Schemas['Retire'] }

export function useRequestAction(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: ActionBody) => {
      const path = { params: { path: { request_id: id } } }
      switch (body.action) {
        case 'dept_approve':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/dept-approve', {
              ...path,
              body: { comment: body.comment },
            }),
          )
        case 'dept_reject':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/dept-reject', {
              ...path,
              body: { comment: body.comment },
            }),
          )
        case 'funds_check':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/funds-check', {
              ...path,
              body: { available: body.available, comment: body.comment },
            }),
          )
        case 'final_approve':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/final-approve', {
              ...path,
              body: { amount_approved: body.amount_approved, comment: body.comment },
            }),
          )
        case 'final_reject':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/final-reject', {
              ...path,
              body: { comment: body.comment },
            }),
          )
        case 'cancel':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/cancel', {
              ...path,
              body: { comment: body.comment },
            }),
          )
        case 'disburse':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/disburse', { ...path, body: body.body }),
          )
        case 'acknowledge':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/acknowledge', {
              ...path,
              body: body.body,
            }),
          )
        case 'retire':
          return unwrap(
            api.POST('/api/v1/fund-requests/{request_id}/retire', { ...path, body: body.body }),
          )
      }
    },
    onSuccess: (detail) => {
      client.setQueryData(['fund-request', id], detail)
      return Promise.all([
        client.invalidateQueries({ queryKey: ['fund-requests'] }),
        client.invalidateQueries({ queryKey: ['vouchers'] }),
      ])
    },
  })
}
