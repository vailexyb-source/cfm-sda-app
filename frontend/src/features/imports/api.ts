// Importing the old Hazina workbooks (BR-ADM-04, Database Design §9): upload, review,
// commit. Needs imports.run and giving.read for the whole church (the Treasurer).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type ImportSummary = Schemas['ImportOut']
export type ImportDetail = Schemas['ImportDetail']
export type ImportWeek = Schemas['WeekOut']
export type ImportGiver = Schemas['GiverOut']
export type ImportRow = Schemas['StagedRow']
export type ImportProblem = Schemas['Problem']
export type GiverChoice = Schemas['Choice']
export type ImportChanges = Partial<Schemas['ImportChanges']>

export const IMPORT_PERMISSION = 'imports.run'
export const IMPORT_ALSO_NEEDS = 'giving.read'
const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
export const MAX_BYTES = 20 * 1024 * 1024

export function useImports() {
  return useQuery({
    queryKey: ['imports'],
    queryFn: () => unwrap(api.GET('/api/v1/imports')),
  })
}

export function useImport(id: number) {
  return useQuery({
    queryKey: ['imports', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/imports/{import_id}', { params: { path: { import_id: id } } })),
  })
}

/** The workbook goes as the request body itself, not as a form. */
export function useUpload() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (file: File) =>
      unwrap(
        api.POST('/api/v1/imports/hazina', {
          params: { query: { file_name: file.name } },
          body: file as unknown as string,
          bodySerializer: (body) => body as unknown as BodyInit,
          headers: { 'Content-Type': XLSX },
        }),
      ),
    onSuccess: (job) => {
      client.setQueryData(['imports', job.id], job)
      void client.invalidateQueries({ queryKey: ['imports'], exact: true })
    },
  })
}

function useSetImport() {
  const client = useQueryClient()
  return (job: ImportDetail) => {
    client.setQueryData(['imports', job.id], job)
    void client.invalidateQueries({ queryKey: ['imports'], exact: true })
  }
}

export function useChangeImport(id: number) {
  const set = useSetImport()
  return useMutation({
    mutationFn: (changes: ImportChanges) =>
      unwrap(
        api.PATCH('/api/v1/imports/{import_id}', {
          params: { path: { import_id: id } },
          body: { weeks: [], givers: [], ...changes },
        }),
      ),
    onSuccess: set,
  })
}

export function useFinishImport(id: number) {
  const set = useSetImport()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (step: 'commit' | 'discard') =>
      unwrap(
        step === 'commit'
          ? api.POST('/api/v1/imports/{import_id}/commit', {
              params: { path: { import_id: id } },
            })
          : api.POST('/api/v1/imports/{import_id}/discard', {
              params: { path: { import_id: id } },
            }),
      ),
    onSuccess: (job) => {
      set(job)
      void client.invalidateQueries({ queryKey: ['batches'] })
    },
  })
}

/** A value for the giver select: "MEMBER:12", "HOUSEHOLD:3", "VISITOR", "ANONYMOUS". */
export function choiceValue(choice: GiverChoice): string {
  if (choice.giver_type === 'MEMBER') return `MEMBER:${choice.member_id ?? ''}`
  if (choice.giver_type === 'HOUSEHOLD') return `HOUSEHOLD:${choice.household_id ?? ''}`
  return choice.giver_type
}

export function parseChoice(value: string): GiverChoice {
  const [type, id] = value.split(':')
  if (type === 'MEMBER') return { giver_type: 'MEMBER', member_id: Number(id) }
  if (type === 'HOUSEHOLD') return { giver_type: 'HOUSEHOLD', household_id: Number(id) }
  return { giver_type: type === 'ANONYMOUS' ? 'ANONYMOUS' : 'VISITOR' }
}
