// Queries and mutations for members and households (BR-MEM-01 to BR-MEM-09).
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Member = Schemas['MemberOut']
export type MemberListItem = Schemas['MemberListItem']
export type MemberCreate = Schemas['MemberCreate']
export type MemberUpdate = Schemas['MemberUpdate']
export type StatusChange = Schemas['StatusChange']
export type Duplicate = Schemas['DuplicateOut']
export type MembershipStatus = Schemas['MembershipStatus']
export type Household = Schemas['HouseholdOut']
export type HouseholdDetail = Schemas['HouseholdDetail']

export const PAGE_SIZE = 50

export interface MemberQuery {
  q?: string
  status?: MembershipStatus[]
  gender?: Schemas['Gender']
  age_band?: '0-12' | '13-18' | '19-35' | '36-59' | '60+' | 'UNKNOWN'
  household_id?: number
  page?: number
}

export function useMembers(query: MemberQuery) {
  return useQuery({
    queryKey: ['members', query],
    queryFn: () =>
      unwrap(api.GET('/api/v1/members', { params: { query: { ...query, page_size: PAGE_SIZE } } })),
    placeholderData: (previous) => previous,
  })
}

export function useMember(id: number, enabled = true) {
  return useQuery({
    queryKey: ['member', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/members/{member_id}', { params: { path: { member_id: id } } })),
    enabled,
  })
}

export function useMemberHistory(id: number) {
  return useQuery({
    queryKey: ['member-history', id],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/members/{member_id}/history', { params: { path: { member_id: id } } }),
      ),
  })
}

export function findDuplicates(query: {
  first_name: string
  last_name: string
  date_of_birth?: string | null
  phone?: string | null
}) {
  return unwrap(api.GET('/api/v1/members/duplicates', { params: { query } }))
}

/** After any member change: lists, the profile and its history are out of date. */
function useInvalidateMembers() {
  const client = useQueryClient()
  return (id?: number) =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['members'] }),
      client.invalidateQueries({ queryKey: ['households'] }),
      client.invalidateQueries({ queryKey: ['household'] }),
      ...(id === undefined
        ? []
        : [
            client.invalidateQueries({ queryKey: ['member', id] }),
            client.invalidateQueries({ queryKey: ['member-history', id] }),
          ]),
    ])
}

export function useCreateMember() {
  const invalidate = useInvalidateMembers()
  return useMutation({
    mutationFn: (body: MemberCreate) => unwrap(api.POST('/api/v1/members', { body })),
    onSuccess: () => invalidate(),
  })
}

export function useUpdateMember(id: number) {
  const invalidate = useInvalidateMembers()
  return useMutation({
    mutationFn: (body: MemberUpdate) =>
      unwrap(
        api.PATCH('/api/v1/members/{member_id}', { params: { path: { member_id: id } }, body }),
      ),
    onSuccess: () => invalidate(id),
  })
}

export function useChangeStatus(id: number) {
  const invalidate = useInvalidateMembers()
  return useMutation({
    mutationFn: (body: StatusChange) =>
      unwrap(
        api.POST('/api/v1/members/{member_id}/status', {
          params: { path: { member_id: id } },
          body,
        }),
      ),
    onSuccess: () => invalidate(id),
  })
}

/** Downloads the member list as an Excel file (audited by the server as EXPORT). */
export async function exportMembers(query: MemberQuery, lang: 'sw' | 'en') {
  const { page: _page, ...filters } = query
  const blob = await unwrap(
    api.GET('/api/v1/members/export', {
      params: { query: { ...filters, lang } },
      parseAs: 'blob',
    }),
  )
  const url = URL.createObjectURL(blob as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = lang === 'sw' ? 'waumini.xlsx' : 'members.xlsx'
  link.click()
  URL.revokeObjectURL(url)
}

// --- Households ------------------------------------------------------------------------

export function useHouseholds(query: { q?: string; include_inactive?: boolean; page?: number }) {
  return useQuery({
    queryKey: ['households', query],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/households', { params: { query: { ...query, page_size: PAGE_SIZE } } }),
      ),
    placeholderData: (previous) => previous,
  })
}

/** Every active household, for choosing one on the member form. */
export function useHouseholdChoices() {
  return useQuery({
    queryKey: ['households', 'choices'],
    queryFn: () => unwrap(api.GET('/api/v1/households', { params: { query: { page_size: 200 } } })),
  })
}

export function useHousehold(id: number) {
  return useQuery({
    queryKey: ['household', id],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/households/{household_id}', { params: { path: { household_id: id } } }),
      ),
  })
}

export function useSaveHousehold(id?: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['HouseholdUpdate']) =>
      id === undefined
        ? unwrap(api.POST('/api/v1/households', { body: { ...body, name: body.name ?? '' } }))
        : unwrap(
            api.PATCH('/api/v1/households/{household_id}', {
              params: { path: { household_id: id } },
              body,
            }),
          ),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['households'] }),
        client.invalidateQueries({ queryKey: ['household'] }),
        client.invalidateQueries({ queryKey: ['members'] }),
        client.invalidateQueries({ queryKey: ['member'] }),
      ]),
  })
}

export function useChurches() {
  return useQuery({
    queryKey: ['churches'],
    queryFn: () => unwrap(api.GET('/api/v1/churches')),
  })
}

/** Members whose name, number or phone match, with one of these statuses (a picker). */
/** Members for a drop-down: the first ones by name when `q` is empty, else the matches. */
export function useMemberOptions(q: string, statuses: MembershipStatus[], enabled: boolean) {
  return useQuery({
    queryKey: ['members', 'options', q, statuses],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/members', {
          params: { query: { q: q || undefined, status: statuses, page_size: 20 } },
        }),
      ),
    enabled,
    placeholderData: keepPreviousData,
  })
}

export function useMemberSearch(q: string, statuses: MembershipStatus[]) {
  return useQuery({
    queryKey: ['members', 'search', q, statuses],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/members', { params: { query: { q, status: statuses, page_size: 8 } } }),
      ),
    enabled: q.trim().length >= 2,
  })
}
