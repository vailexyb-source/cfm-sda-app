// User administration (G39): accounts, roles, password and two-step resets. Only
// `users.manage` (the administrator) reaches these endpoints.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { api, unwrap, type Schemas } from '../../api/client'
import { parseServerTime } from '../../lib/format'

export type User = Schemas['UserDetailOut']
export type RoleGrant = Schemas['RoleGrantIn']
export type Role = Schemas['RoleOut']
export type UserCreate = Schemas['UserCreate']
export type UserUpdate = Schemas['UserUpdate']
export const PAGE_SIZE = 50

/** Roles that may be limited to a department; a department leader always is. */
export const SCOPED_ROLES = ['DEPT_LEADER', 'ELDER'] as const
export const NEEDS_DEPARTMENT = ['DEPT_LEADER'] as const

export interface UserQuery {
  q?: string
  role?: string
  active?: boolean
  page?: number
}

export function useUsers(query: UserQuery) {
  return useQuery({
    queryKey: ['users', 'list', query],
    queryFn: () =>
      unwrap(api.GET('/api/v1/users', { params: { query: { ...query, page_size: PAGE_SIZE } } })),
    placeholderData: keepPreviousData,
  })
}

export function useUser(id: number) {
  return useQuery({
    queryKey: ['user', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/users/{user_id}', { params: { path: { user_id: id } } })),
  })
}

export function useRoles() {
  return useQuery({
    queryKey: ['roles'],
    queryFn: () => unwrap(api.GET('/api/v1/roles')),
    staleTime: Infinity,
  })
}

export function useDepartmentNames() {
  return useQuery({
    queryKey: ['departments', 'all'],
    queryFn: () =>
      unwrap(api.GET('/api/v1/departments', { params: { query: { include_inactive: true } } })),
  })
}

/** After any change: the list and the user's page read again (with the member's name). */
function useRefresh() {
  const queryClient = useQueryClient()
  return (id?: number) => {
    void queryClient.invalidateQueries({ queryKey: ['users'] })
    if (id !== undefined) void queryClient.invalidateQueries({ queryKey: ['user', id] })
  }
}

export function useCreateUser() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (body: UserCreate) => unwrap(api.POST('/api/v1/users', { body })),
    onSuccess: () => refresh(),
  })
}

export function useUpdateUser(id: number) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (body: UserUpdate) =>
      unwrap(api.PATCH('/api/v1/users/{user_id}', { params: { path: { user_id: id } }, body })),
    onSuccess: () => refresh(id),
  })
}

export function useSetRoles(id: number) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (roles: RoleGrant[]) =>
      unwrap(
        api.PUT('/api/v1/users/{user_id}/roles', {
          params: { path: { user_id: id } },
          body: { roles },
        }),
      ),
    onSuccess: () => refresh(id),
  })
}

export type UserAction = 'reset-password' | 'reset-mfa' | 'unlock' | 'force-logout'

export function useUserAction(id: number) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (action: UserAction) => {
      const path = { params: { path: { user_id: id } } }
      switch (action) {
        case 'reset-password': {
          const out = await unwrap(api.POST('/api/v1/users/{user_id}/reset-password', path))
          return out.temporary_password
        }
        case 'reset-mfa':
          await unwrap(api.POST('/api/v1/users/{user_id}/reset-mfa', path))
          return null
        case 'unlock':
          await unwrap(api.POST('/api/v1/users/{user_id}/unlock', path))
          return null
        case 'force-logout':
          await unwrap(api.POST('/api/v1/users/{user_id}/force-logout', path))
          return null
      }
    },
    onSuccess: () => refresh(id),
  })
}

/** Locked after too many wrong passwords, until the time passes or an admin unlocks. */
export function isLocked(user: Pick<User, 'locked_until'>, now = Date.now()): boolean {
  return user.locked_until !== null && parseServerTime(user.locked_until).getTime() > now
}

/** Same grants, whatever the order (to tell whether the roles changed). */
export function sameGrants(a: RoleGrant[], b: RoleGrant[]): boolean {
  const key = (g: RoleGrant) => `${g.role_code}:${g.department_id ?? ''}`
  const left = a.map(key).sort()
  const right = b.map(key).sort()
  return left.length === right.length && left.every((k, i) => k === right[i])
}

/** "Kiongozi wa Idara (Department Leader): Kwaya": a grant as read in lists. */
export function useGrantText() {
  const { i18n } = useTranslation()
  const roles = useRoles()
  const departments = useDepartmentNames()
  const english = i18n.resolvedLanguage === 'en'
  return (grant: { role_code: string; department_id?: number | null }) => {
    const role = roles.data?.find((r) => r.code === grant.role_code)?.name ?? grant.role_code
    if (!grant.department_id) return role
    const d = departments.data?.find((x) => x.id === grant.department_id)
    return `${role}: ${d ? (english ? d.name_en : d.name_sw) : `#${grant.department_id}`}`
  }
}
