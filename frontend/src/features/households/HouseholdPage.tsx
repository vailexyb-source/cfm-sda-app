import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useHousehold } from '../members/api'
import { useEnumLabel } from '../members/labels'
import { StatusBadge } from '../members/StatusBadge'
import { HouseholdDialog } from './HouseholdDialog'

export function HouseholdPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const canWrite = useCan('members.write')
  const canSeeGiving = useCan('giving.read', { wholeChurch: true })
  const id = Number(useParams().id)
  const household = useHousehold(id)
  const [editing, setEditing] = useState(false)
  const closeDialog = useCallback(() => setEditing(false), [])

  if (household.isError) return <Alert tone="error">{errorMessage(household.error)}</Alert>
  if (!household.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  const h = household.data

  return (
    <>
      <PageHeader
        title={h.name}
        subtitle={
          <>
            {[h.address, h.phone].filter(Boolean).join(' · ')}
            {!h.is_active && <span className="ml-2">({t('common.inactive')})</span>}
          </>
        }
        actions={
          <>
            {canSeeGiving && (
              <Link
                to={`/reports/giving?household_id=${h.id}`}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                {t('reports.lists.givingStatement')}
              </Link>
            )}
            {canWrite && (
              <Button variant="secondary" onClick={() => setEditing(true)}>
                {t('common.edit')}
              </Button>
            )}
          </>
        }
      />
      {editing && <HouseholdDialog household={h} onClose={closeDialog} />}

      <h2 className="mb-2 font-semibold">{t('households.members', { count: h.members.length })}</h2>
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-100 text-left text-slate-700">
            <tr>
              <th className="px-3 py-2">{t('member.fields.member_no')}</th>
              <th className="px-3 py-2">{t('member.fields.full_name')}</th>
              <th className="px-3 py-2">{t('member.fields.gender')}</th>
              <th className="px-3 py-2">{t('member.fields.age')}</th>
              <th className="px-3 py-2">{t('member.fields.membership_status')}</th>
            </tr>
          </thead>
          <tbody>
            {h.members.map((m) => (
              <tr key={m.id} className="border-t border-slate-100">
                <td className="px-3 py-2 font-mono text-xs">{m.member_no}</td>
                <td className="px-3 py-2">
                  <Link to={`/members/${m.id}`} className="text-brand-700 hover:underline">
                    {m.full_name}
                  </Link>
                </td>
                <td className="px-3 py-2">{label('gender', m.gender)}</td>
                <td className="px-3 py-2">{m.age ?? ''}</td>
                <td className="px-3 py-2">
                  <StatusBadge status={m.membership_status} />
                </td>
              </tr>
            ))}
            {h.members.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                  {t('households.noMembers')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  )
}
