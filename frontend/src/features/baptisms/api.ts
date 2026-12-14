// Baptism events, the people baptized and their certificates (step 20, BR-BAP-01..05).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type BaptismEvent = Schemas['EventOut']
export type BaptismSummary = Schemas['EventSummary']
export type BaptismRecord = Schemas['BaptismRecordOut']
export type CandidateAdd = Schemas['CandidateAdd']

/** Who may open the baptism screens: the clerk, and whole-church member readers. */
export const BAPTISM_READERS = ['baptisms.manage', 'members.read'] as const

export function useBaptismEvents(query: { date_from?: string; date_to?: string }) {
  return useQuery({
    queryKey: ['baptism-events', query],
    queryFn: () => unwrap(api.GET('/api/v1/baptism-events', { params: { query } })),
  })
}

export function useBaptismEvent(id: number) {
  return useQuery({
    queryKey: ['baptism-event', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/baptism-events/{event_id}', { params: { path: { event_id: id } } })),
  })
}

export function useMemberBaptism(memberId: number) {
  return useQuery({
    queryKey: ['baptism-records', memberId],
    queryFn: () =>
      unwrap(api.GET('/api/v1/baptism-records', { params: { query: { member_id: memberId } } })),
  })
}

function useStore() {
  const client = useQueryClient()
  return (event: BaptismEvent) =>
    Promise.all([
      client.setQueryData(['baptism-event', event.id], event),
      client.invalidateQueries({ queryKey: ['baptism-events'] }),
    ])
}

export function useCreateBaptismEvent() {
  const store = useStore()
  return useMutation({
    mutationFn: (body: Schemas['EventCreate']) =>
      unwrap(api.POST('/api/v1/baptism-events', { body })),
    onSuccess: store,
  })
}

export function useUpdateBaptismEvent(id: number) {
  const store = useStore()
  return useMutation({
    mutationFn: (body: Schemas['EventUpdate']) =>
      unwrap(
        api.PATCH('/api/v1/baptism-events/{event_id}', {
          params: { path: { event_id: id } },
          body,
        }),
      ),
    onSuccess: store,
  })
}

/** A new person or a known record becomes a member joined by baptism. */
export function useAddCandidate(id: number) {
  const store = useStore()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: CandidateAdd) =>
      unwrap(
        api.POST('/api/v1/baptism-events/{event_id}/candidates', {
          params: { path: { event_id: id } },
          body,
        }),
      ),
    onSuccess: (event) =>
      Promise.all([
        store(event),
        client.invalidateQueries({ queryKey: ['members'] }),
        client.invalidateQueries({ queryKey: ['member'] }),
        client.invalidateQueries({ queryKey: ['member-history'] }),
        client.invalidateQueries({ queryKey: ['baptism-records'] }),
      ]),
  })
}

/** Downloads the Cheti cha Ubatizo (the server records the download). */
export async function downloadCertificate(record: BaptismRecord) {
  const blob = await unwrap(
    api.GET('/api/v1/baptism-records/{record_id}/certificate.pdf', {
      params: { path: { record_id: record.id } },
      parseAs: 'blob',
    }),
  )
  const url = URL.createObjectURL(blob as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `cheti-cha-ubatizo-${record.certificate_no}.pdf`
  link.click()
  URL.revokeObjectURL(url)
}
