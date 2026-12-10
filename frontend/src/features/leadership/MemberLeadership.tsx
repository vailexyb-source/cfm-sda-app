import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Alert } from '../../components/ui/Alert'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useLeadershipHistory } from './api'
import { usePositionName } from './names'
import { AppointmentDates } from './parts'

/** BR-DEP-07: every position the member has held, newest term first. */
export function MemberLeadership({ memberId }: { memberId: number }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const positionName = usePositionName()
  const history = useLeadershipHistory({ member_id: memberId })
  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 font-semibold">{t('leadership.memberHistory')}</h2>
      {history.isError && <Alert tone="error">{errorMessage(history.error)}</Alert>}
      {history.data?.length === 0 && (
        <p className="text-sm text-slate-500">{t('leadership.noPositions')}</p>
      )}
      <ul className="space-y-2">
        {history.data?.map((a) => (
          <li key={a.id} className="text-sm">
            <Link to={`/leadership/${a.term_id}`} className="text-brand-700 hover:underline">
              {t('leadership.termName', { year: a.term_year })}
            </Link>
            {' · '}
            <span className="font-medium">{positionName(a)}</span> <AppointmentDates a={a} />
          </li>
        ))}
      </ul>
    </section>
  )
}
