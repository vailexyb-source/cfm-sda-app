// The audit log (Security §7): read-only, newest first, for audit.read (administrator,
// pastor, auditor).
import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type AuditEntry = Schemas['AuditLogOut']
export const PAGE_SIZE = 50

export interface AuditQuery {
  user_id?: number
  action?: string
  entity_type?: string
  entity_id?: string
  date_from?: string
  date_to?: string
}

export function useAuditLog(query: AuditQuery, page: number) {
  return useQuery({
    queryKey: ['audit-logs', query, page],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/audit-logs', {
          params: { query: { ...query, page, page_size: PAGE_SIZE } },
        }),
      ),
    placeholderData: keepPreviousData,
  })
}

export function useAuditFacets() {
  return useQuery({
    queryKey: ['audit-logs', 'facets'],
    queryFn: () => unwrap(api.GET('/api/v1/audit-logs/facets')),
  })
}

/** The filtered log as Excel (at most 10,000 entries; the download is itself audited). */
export async function downloadAuditLog(query: AuditQuery, name: string) {
  const blob = (await unwrap(
    api.GET('/api/v1/audit-logs/export', { params: { query }, parseAs: 'blob' }),
  )) as unknown as Blob
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

export interface FieldChange {
  field: string
  before: string
  after: string
  changed: boolean
}

function shown(value: unknown): string {
  if (value === undefined || value === null || value === '') return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

/** Before and after side by side, one row per field, changed fields marked. */
export function fieldChanges(
  before: Record<string, unknown> | null | undefined,
  after: Record<string, unknown> | null | undefined,
): FieldChange[] {
  const fields = [...new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])]
  return fields.map((field) => {
    const b = shown(before?.[field])
    const a = shown(after?.[field])
    return { field, before: b, after: a, changed: before != null && after != null && a !== b }
  })
}
