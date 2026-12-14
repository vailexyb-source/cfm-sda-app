// Assets, their history and disposals (step 21, BR-AST-01..08).
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { api, unwrap, type Schemas } from '../../api/client'

export type Asset = Schemas['AssetOut']
export type AssetItem = Schemas['AssetListItem']
export type AssetStatus = Schemas['AssetStatus']
export type Category = Schemas['CategoryOut']
export type Disposal = Schemas['DisposalOut']
export type DisposalStatus = Schemas['DisposalStatus']

export const CONDITIONS = ['NEW', 'GOOD', 'FAIR', 'POOR', 'DAMAGED'] as const
export const ASSET_STATUSES = [
  'ACTIVE',
  'UNDER_REPAIR',
  'LOST',
  'PENDING_DISPOSAL',
  'DISPOSED',
] as const
export const HAND_STATUSES = ['ACTIVE', 'UNDER_REPAIR', 'LOST'] as const
export const ACQUISITION_METHODS = ['PURCHASE', 'DONATION', 'CONSTRUCTION', 'OTHER'] as const
export const EXPIRY_TYPES = [
  'WARRANTY',
  'INSURANCE',
  'LICENSE',
  'REGISTRATION',
  'CERTIFICATE',
  'OTHER',
] as const
export const DISPOSAL_METHODS = [
  'SALE',
  'DONATION',
  'SCRAP',
  'WRITE_OFF',
  'THEFT_LOSS',
  'TRADE_IN',
] as const

export interface AssetQuery {
  q?: string
  category_id?: number
  department_id?: number
  status?: AssetStatus[]
  expiring?: boolean
}

/** The department's name in the screen's language. */
export function useDepartmentName() {
  const { i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  return (d: { name_sw: string; name_en: string } | null | undefined) =>
    d ? (english ? d.name_en : d.name_sw) : ''
}

export function useAssets(query: AssetQuery) {
  return useQuery({
    queryKey: ['assets', query],
    queryFn: () => unwrap(api.GET('/api/v1/assets', { params: { query } })),
    placeholderData: keepPreviousData,
  })
}

export function useAsset(id: number) {
  return useQuery({
    queryKey: ['asset', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/assets/{asset_id}', { params: { path: { asset_id: id } } })),
  })
}

export function useCategories() {
  return useQuery({
    queryKey: ['asset-categories'],
    queryFn: () => unwrap(api.GET('/api/v1/asset-categories')),
  })
}

export function useDisposals(query: {
  status?: DisposalStatus[]
  date_from?: string
  date_to?: string
}) {
  return useQuery({
    queryKey: ['asset-disposals', query],
    queryFn: () => unwrap(api.GET('/api/v1/asset-disposals', { params: { query } })),
  })
}

function useInvalidate() {
  const client = useQueryClient()
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['assets'] }),
      client.invalidateQueries({ queryKey: ['asset'] }),
      client.invalidateQueries({ queryKey: ['asset-disposals'] }),
    ])
}

export function useCreateAsset() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: Schemas['AssetCreate']) => unwrap(api.POST('/api/v1/assets', { body })),
    onSuccess: invalidate,
  })
}

export function useUpdateAsset(id: number) {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: Schemas['AssetUpdate']) =>
      unwrap(api.PATCH('/api/v1/assets/{asset_id}', { params: { path: { asset_id: id } }, body })),
    onSuccess: invalidate,
  })
}

export function useRequestDisposal(id: number) {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: Schemas['DisposalCreate']) =>
      unwrap(
        api.POST('/api/v1/assets/{asset_id}/disposals', {
          params: { path: { asset_id: id } },
          body,
        }),
      ),
    onSuccess: invalidate,
  })
}

export type DisposalStep =
  | { step: 'approve' | 'reject'; body: Schemas['DisposalDecision'] }
  | { step: 'complete'; body: Schemas['DisposalCompletion'] }
  | { step: 'cancel'; body: Schemas['DisposalClosing'] }

export function useDisposalStep(id: number) {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (change: DisposalStep) => {
      const path = { params: { path: { disposal_id: id } } }
      switch (change.step) {
        case 'approve':
          return unwrap(
            api.POST('/api/v1/asset-disposals/{disposal_id}/approve', {
              ...path,
              body: change.body,
            }),
          )
        case 'reject':
          return unwrap(
            api.POST('/api/v1/asset-disposals/{disposal_id}/reject', {
              ...path,
              body: change.body,
            }),
          )
        case 'complete':
          return unwrap(
            api.POST('/api/v1/asset-disposals/{disposal_id}/complete', {
              ...path,
              body: change.body,
            }),
          )
        case 'cancel':
          return unwrap(
            api.POST('/api/v1/asset-disposals/{disposal_id}/cancel', {
              ...path,
              body: change.body,
            }),
          )
      }
    },
    onSuccess: invalidate,
  })
}

export function useSaveCategory() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (
      change:
        | { id: null; body: Schemas['CategoryCreate'] }
        | { id: number; body: Schemas['CategoryUpdate'] },
    ) =>
      change.id === null
        ? unwrap(api.POST('/api/v1/asset-categories', { body: change.body }))
        : unwrap(
            api.PATCH('/api/v1/asset-categories/{category_id}', {
              params: { path: { category_id: change.id } },
              body: change.body,
            }),
          ),
    onSuccess: () => client.invalidateQueries({ queryKey: ['asset-categories'] }),
  })
}

export type DisposalStepName = 'approve' | 'reject' | 'complete' | 'cancel'

/** The step buttons' and dialogs' titles. */
export function useStepTitles() {
  const { t } = useTranslation()
  return {
    approve: t('disposals.approve'),
    reject: t('disposals.reject'),
    complete: t('disposals.complete'),
    cancel: t('disposals.cancel'),
  } satisfies Record<DisposalStepName, string>
}
