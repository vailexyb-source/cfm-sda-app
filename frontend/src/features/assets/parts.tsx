import { useTranslation } from 'react-i18next'

import { formatDate } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import type { AssetStatus, DisposalStatus } from './api'

const ASSET_TONES: Record<AssetStatus, string> = {
  ACTIVE: 'bg-green-100 text-green-800',
  UNDER_REPAIR: 'bg-sky-100 text-sky-800',
  LOST: 'bg-red-100 text-red-800',
  PENDING_DISPOSAL: 'bg-amber-100 text-amber-900',
  DISPOSED: 'bg-slate-200 text-slate-700',
}

const DISPOSAL_TONES: Record<DisposalStatus, string> = {
  REQUESTED: 'bg-sky-100 text-sky-800',
  APPROVED: 'bg-indigo-100 text-indigo-800',
  COMPLETED: 'bg-green-100 text-green-800',
  REJECTED: 'bg-red-100 text-red-800',
  CANCELLED: 'bg-slate-200 text-slate-700',
}

export function AssetStatusPill({ status }: { status: AssetStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${ASSET_TONES[status]}`}>
      {label('assetStatus', status)}
    </span>
  )
}

export function DisposalStatusPill({ status }: { status: DisposalStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DISPOSAL_TONES[status]}`}>
      {label('disposalStatus', status)}
    </span>
  )
}

/** BR-AST-03: red once expired, amber within the alert days; nothing without an expiry
 * (BRL-11) or once disposed. */
export function ExpiryBadge({
  asset,
  alertDays,
}: {
  asset: {
    expiry_date: string | null
    expires_in_days: number | null
    expiry_type: string | null
    status: AssetStatus
  }
  alertDays: number
}) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const days = asset.expires_in_days
  if (asset.expiry_date === null || days === null) return null
  const what = label('expiryType', asset.expiry_type)
  const date = formatDate(asset.expiry_date)
  if (asset.status !== 'DISPOSED' && days < 0)
    return (
      <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
        {t('assets.expired', { what, date })}
      </span>
    )
  if (asset.status !== 'DISPOSED' && days <= alertDays)
    return (
      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
        {t('assets.expiresIn', { what, count: days })}
      </span>
    )
  return (
    <span className="text-xs text-slate-600">
      {what}: {date}
    </span>
  )
}
