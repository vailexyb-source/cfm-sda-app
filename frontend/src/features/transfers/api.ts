// Membership transfers in and out (step 19, BR-TRF-01..07).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Transfer = Schemas['TransferOut']
export type TransferStatus = Schemas['TransferStatus']
export type Direction = Schemas['Direction']
export type Church = Schemas['ChurchOut']
export type TransferOutCreate = Schemas['TransferOutCreate']
export type TransferInCreate = Schemas['TransferInCreate']

/** Who may open the transfer screens: the clerk, and whole-church member readers. */
export const TRANSFER_READERS = ['transfers.manage', 'members.read'] as const

export interface TransferQuery {
  direction?: Direction
  open_only?: boolean
  member_id?: number
}

/** "Ngarenaro, Arusha, NETC" */
export function churchName(c: Church) {
  return [c.name, c.district_name, c.conference_name].filter(Boolean).join(', ')
}

export function useTransfers(query: TransferQuery) {
  return useQuery({
    queryKey: ['transfers', query],
    queryFn: () => unwrap(api.GET('/api/v1/transfers', { params: { query } })),
  })
}

export function useTransfer(id: number) {
  return useQuery({
    queryKey: ['transfer', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/transfers/{transfer_id}', { params: { path: { transfer_id: id } } })),
  })
}

export function useChurches(q: string) {
  return useQuery({
    queryKey: ['churches', q],
    queryFn: () => unwrap(api.GET('/api/v1/churches', { params: { query: { q } } })),
  })
}

export function useCreateChurch() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['ChurchCreate']) => unwrap(api.POST('/api/v1/churches', { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: ['churches'] }),
  })
}

/** After any transfer change: lists, the transfer and the member are out of date. */
function useInvalidate() {
  const client = useQueryClient()
  return (transfer: Transfer) =>
    Promise.all([
      client.setQueryData(['transfer', transfer.id], transfer),
      client.invalidateQueries({ queryKey: ['transfers'] }),
      client.invalidateQueries({ queryKey: ['members'] }),
      client.invalidateQueries({ queryKey: ['member', transfer.member_id] }),
      client.invalidateQueries({ queryKey: ['member-history', transfer.member_id] }),
      client.invalidateQueries({ queryKey: ['leadership-history'] }),
    ])
}

export function useCreateTransfer() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (
      change:
        { direction: 'OUT'; body: TransferOutCreate } | { direction: 'IN'; body: TransferInCreate },
    ) =>
      change.direction === 'OUT'
        ? unwrap(api.POST('/api/v1/transfers/out', { body: change.body }))
        : unwrap(api.POST('/api/v1/transfers/in', { body: change.body })),
    onSuccess: invalidate,
  })
}

export type TransferStep =
  | { step: 'approve'; body: Schemas['TransferApproval'] }
  | { step: 'send_letter'; body: Schemas['LetterSent'] }
  | { step: 'complete'; body: Schemas['Completion'] }
  | { step: 'reject' | 'cancel'; body: Schemas['Closing'] }

export function useTransferStep(id: number) {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (change: TransferStep) => {
      const path = { params: { path: { transfer_id: id } } }
      switch (change.step) {
        case 'approve':
          return unwrap(
            api.POST('/api/v1/transfers/{transfer_id}/approve', { ...path, body: change.body }),
          )
        case 'send_letter':
          return unwrap(
            api.POST('/api/v1/transfers/{transfer_id}/send-letter', { ...path, body: change.body }),
          )
        case 'complete':
          return unwrap(
            api.POST('/api/v1/transfers/{transfer_id}/complete', { ...path, body: change.body }),
          )
        case 'reject':
          return unwrap(
            api.POST('/api/v1/transfers/{transfer_id}/reject', { ...path, body: change.body }),
          )
        case 'cancel':
          return unwrap(
            api.POST('/api/v1/transfers/{transfer_id}/cancel', { ...path, body: change.body }),
          )
      }
    },
    onSuccess: invalidate,
  })
}

/** Downloads the Barua ya Uhamisho (the server records the download). */
export async function downloadLetter(transfer: Transfer) {
  const blob = await unwrap(
    api.GET('/api/v1/transfers/{transfer_id}/letter.pdf', {
      params: { path: { transfer_id: transfer.id } },
      parseAs: 'blob',
    }),
  )
  const url = URL.createObjectURL(blob as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `barua-ya-uhamisho-${transfer.letter_no}.pdf`
  link.click()
  URL.revokeObjectURL(url)
}
