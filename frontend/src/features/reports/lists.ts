// Printed lists (step 23, BR-RPT-09..11): leadership, membership and assets; and the
// member giving statement (step 27, BR-RPT-06), which is confidential. The server
// builds one Kiswahili body for the screen, the PDF and the Excel file.
import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type ListReport = Schemas['ListReport']
export type ReportTable = Schemas['ReportTable']
export type ReportCell = ReportTable['rows'][number][number]
export type FileFormat = 'pdf' | 'xlsx'

export const MEMBERSHIP_REPORTS = ['stats', 'register', 'baptisms', 'transfers', 'deaths'] as const
export type MembershipReport = (typeof MEMBERSHIP_REPORTS)[number]
export const ASSET_REPORTS = ['register', 'expiring', 'disposed'] as const
export type AssetReport = (typeof ASSET_REPORTS)[number]
export const MEMBER_STATUSES = [
  'ACTIVE',
  'NON_MEMBER',
  'INACTIVE',
  'TRANSFERRED_OUT',
  'DECEASED',
  'REMOVED',
] as const
export type MemberStatus = (typeof MEMBER_STATUSES)[number]

export type ListSource =
  | {
      kind: 'membership'
      query: { type: MembershipReport; date_from?: string; date_to?: string; status?: MemberStatus }
    }
  | { kind: 'assets'; query: { type: AssetReport; date_from?: string; date_to?: string } }
  | { kind: 'leadership'; query: { term_id: number } }
  | { kind: 'own'; query: { date_from?: string; date_to?: string } }
  | {
      kind: 'giving'
      query: { member_id?: number; household_id?: number; date_from?: string; date_to?: string }
    }

// The same paths also serve the PDF and Excel files, so the generated types are unions.
async function fetchList(source: ListSource, format: 'json' | FileFormat): Promise<unknown> {
  const parseAs = format === 'json' ? 'json' : 'blob'
  switch (source.kind) {
    case 'membership':
      return unwrap(
        api.GET('/api/v1/reports/membership', {
          params: { query: { ...source.query, format } },
          parseAs,
        }),
      )
    case 'assets':
      return unwrap(
        api.GET('/api/v1/reports/assets', {
          params: { query: { ...source.query, format } },
          parseAs,
        }),
      )
    case 'leadership':
      return unwrap(
        api.GET('/api/v1/reports/leadership', {
          params: { query: { ...source.query, format } },
          parseAs,
        }),
      )
    case 'own':
      return unwrap(
        api.GET('/api/v1/reports/my-giving', {
          params: { query: { ...source.query, format } },
          parseAs,
        }),
      )
    case 'giving':
      return unwrap(
        api.GET('/api/v1/reports/giving-statement', {
          params: { query: { ...source.query, format } },
          parseAs,
        }),
      )
  }
}

export function useListReport(source: ListSource, enabled = true) {
  return useQuery({
    queryKey: ['reports', 'list', source],
    queryFn: async () => (await fetchList(source, 'json')) as ListReport,
    placeholderData: keepPreviousData,
    enabled,
  })
}

/** Downloads the list as a PDF or Excel file (the server records the export). */
export async function downloadList(source: ListSource, format: FileFormat, name: string) {
  const blob = (await fetchList(source, format)) as Blob
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${name}.${format}`
  link.click()
  URL.revokeObjectURL(url)
}
