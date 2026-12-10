// Leadership terms, positions and appointments (step 18, BR-DEP-02..08).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Position = Schemas['PositionOut']
export type PositionCreate = Schemas['PositionCreate']
export type Term = Schemas['TermOut']
export type TermDetail = Schemas['TermDetail']
export type TermCreate = Schemas['TermCreate']
export type TermUpdate = Schemas['TermUpdate']
export type Appointment = Schemas['AppointmentOut']
export type AppointmentEnd = Schemas['AppointmentEnd']
export type Skipped = Schemas['Skipped']
export type TermStatus = Schemas['TermStatus']

export function usePositions(includeInactive = false) {
  return useQuery({
    queryKey: ['positions', includeInactive],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/positions', { params: { query: { include_inactive: includeInactive } } }),
      ),
  })
}

export function useActiveDepartments() {
  return useQuery({
    queryKey: ['departments', 'active'],
    queryFn: () => unwrap(api.GET('/api/v1/departments')),
  })
}

export function useTerms() {
  return useQuery({
    queryKey: ['leadership-terms'],
    queryFn: () => unwrap(api.GET('/api/v1/leadership-terms')),
  })
}

export function useTerm(id: number) {
  return useQuery({
    queryKey: ['leadership-term', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/leadership-terms/{term_id}', { params: { path: { term_id: id } } })),
  })
}

export function useLeadershipHistory(query: { member_id?: number; department_id?: number }) {
  return useQuery({
    queryKey: ['leadership-history', query],
    queryFn: () => unwrap(api.GET('/api/v1/leadership-history', { params: { query } })),
  })
}

/** After any change: the term, the list and every history are out of date. */
function useInvalidate() {
  const client = useQueryClient()
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['leadership-terms'] }),
      client.invalidateQueries({ queryKey: ['leadership-term'] }),
      client.invalidateQueries({ queryKey: ['leadership-history'] }),
    ])
}

export function useCreateTerm() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: TermCreate) => unwrap(api.POST('/api/v1/leadership-terms', { body })),
    onSuccess: invalidate,
  })
}

export type TermChange =
  | { action: 'update'; body: TermUpdate }
  | { action: 'activate' }
  | { action: 'close' }
  | { action: 'copy'; sourceId: number }

export function useTermChange(id: number) {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: async (change: TermChange): Promise<{ skipped: Skipped[] }> => {
      const path = { params: { path: { term_id: id } } }
      switch (change.action) {
        case 'update':
          await unwrap(
            api.PATCH('/api/v1/leadership-terms/{term_id}', { ...path, body: change.body }),
          )
          return { skipped: [] }
        case 'activate':
          await unwrap(api.POST('/api/v1/leadership-terms/{term_id}/activate', path))
          return { skipped: [] }
        case 'close':
          await unwrap(api.POST('/api/v1/leadership-terms/{term_id}/close', path))
          return { skipped: [] }
        case 'copy': {
          const result = await unwrap(
            api.POST('/api/v1/leadership-terms/{term_id}/copy-from/{source_id}', {
              params: { path: { term_id: id, source_id: change.sourceId } },
            }),
          )
          return { skipped: result.skipped }
        }
      }
    },
    onSuccess: invalidate,
  })
}

export function useAppoint(termId: number) {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: { position_id: number; member_id: number; start_date?: string | null }) =>
      unwrap(
        api.POST('/api/v1/leadership-terms/{term_id}/appointments', {
          params: { path: { term_id: termId } },
          body: { board_minute_ref: null, ...body },
        }),
      ),
    onSuccess: invalidate,
  })
}

export function useEndAppointment() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: AppointmentEnd }) =>
      unwrap(
        api.POST('/api/v1/appointments/{appointment_id}/end', {
          params: { path: { appointment_id: id } },
          body,
        }),
      ),
    onSuccess: invalidate,
  })
}

export function useRemoveAppointment() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (id: number) =>
      unwrap(
        api.DELETE('/api/v1/appointments/{appointment_id}', {
          params: { path: { appointment_id: id } },
        }),
      ),
    onSuccess: invalidate,
  })
}

export function useCreatePosition() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: PositionCreate) => unwrap(api.POST('/api/v1/positions', { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: ['positions'] }),
  })
}

export function useUpdatePosition() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Schemas['PositionUpdate'] }) =>
      unwrap(
        api.PATCH('/api/v1/positions/{position_id}', {
          params: { path: { position_id: id } },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: ['positions'] }),
  })
}

/** Active members whose name, number or phone match: for choosing a leader. */
export function useActiveMemberSearch(q: string) {
  return useQuery({
    queryKey: ['members', 'active-search', q],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/members', {
          params: { query: { q, status: ['ACTIVE'], page_size: 8 } },
        }),
      ),
    enabled: q.trim().length >= 2,
  })
}
