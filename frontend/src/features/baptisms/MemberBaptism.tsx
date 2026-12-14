import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useCan } from '../../auth/context'
import { formatDate } from '../../lib/format'
import { useMemberBaptism } from './api'
import { CertificateButton } from './BaptismPage'

/** The member's baptism recorded here, with its certificate (BR-BAP-04). */
export function MemberBaptism({ memberId }: { memberId: number }) {
  const { t } = useTranslation()
  const canPrint = useCan('baptisms.manage')
  const records = useMemberBaptism(memberId)
  const record = records.data?.[0]
  if (!record) return null
  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 font-semibold">{t('baptisms.memberSection')}</h2>
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Link
          to={`/baptisms/${record.baptism_event_id}`}
          className="text-brand-700 hover:underline"
        >
          {formatDate(record.event_date)}, {record.location}
        </Link>
        <span className="text-slate-600">{record.officiating_pastor}</span>
        <span className="font-mono text-xs">{record.certificate_no}</span>
        {canPrint && <CertificateButton record={record} />}
      </div>
    </section>
  )
}
