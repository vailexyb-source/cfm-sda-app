import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Alert } from '../../components/ui/Alert'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { churchName, useTransfers } from './api'
import { TransferStatusPill } from './parts'

/** BR-TRF-07: every transfer of the member on their profile. */
export function MemberTransfers({ memberId }: { memberId: number }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const errorMessage = useErrorMessage()
  const transfers = useTransfers({ member_id: memberId })
  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 font-semibold">{t('transfers.memberHistory')}</h2>
      {transfers.isError && <Alert tone="error">{errorMessage(transfers.error)}</Alert>}
      {transfers.data?.length === 0 && (
        <p className="text-sm text-slate-500">{t('transfers.noneForMember')}</p>
      )}
      <ul className="space-y-2">
        {transfers.data?.map((x) => (
          <li key={x.id} className="flex flex-wrap items-center gap-2 text-sm">
            <Link to={`/transfers/${x.id}`} className="text-brand-700 hover:underline">
              {label('direction', x.direction)}: {churchName(x.other_church)}
            </Link>
            <span className="text-xs text-slate-600">{formatDate(x.request_date)}</span>
            <TransferStatusPill status={x.status} />
          </li>
        ))}
      </ul>
    </section>
  )
}
