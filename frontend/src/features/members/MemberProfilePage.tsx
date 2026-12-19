import { useCallback, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatDateTime } from '../../lib/format'
import { MemberLeadership } from '../leadership/MemberLeadership'
import { MemberTransfers } from '../transfers/MemberTransfers'
import { MemberBaptism } from '../baptisms/MemberBaptism'
import { useMember, useMemberHistory, type Member } from './api'
import { ENUM_FIELDS, useEnumLabel } from './labels'
import { MemberAccount } from './MemberAccount'
import { StatusBadge } from './StatusBadge'
import { StatusDialog } from './StatusDialog'

const DATE_FIELDS = new Set(['date_of_birth', 'join_date', 'baptism_date', 'effective_date'])

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm">{children || '—'}</dd>
    </div>
  )
}

export function MemberProfilePage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const member = useMember(id)
  if (member.isError) return <Alert tone="error">{errorMessage(member.error)}</Alert>
  if (!member.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <Profile member={member.data} />
}

function Profile({ member: m }: { member: Member }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const canWrite = useCan('members.write')
  const canChangeStatus = useCan('members.status')
  const canSeeGiving = useCan('giving.read', { wholeChurch: true })
  const [changingStatus, setChangingStatus] = useState(false)
  const closeDialog = useCallback(() => setChangingStatus(false), [])
  const f = (field: string) => t(`member.fields.${field}`)

  return (
    <>
      <PageHeader
        title={m.full_name}
        subtitle={
          <span className="flex items-center gap-2">
            <span className="font-mono">{m.member_no}</span>
            <StatusBadge status={m.membership_status} />
          </span>
        }
        actions={
          <>
            {canSeeGiving && (
              <Link
                to={`/reports/giving?member_id=${m.id}`}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                {t('reports.lists.givingStatement')}
              </Link>
            )}
            {canChangeStatus && (
              <Button variant="secondary" onClick={() => setChangingStatus(true)}>
                {t('members.changeStatus')}
              </Button>
            )}
            {canWrite && (
              <Link
                to={`/members/${m.id}/edit`}
                className="bg-brand-700 hover:bg-brand-900 rounded-md px-4 py-2 text-sm font-medium text-white"
              >
                {t('common.edit')}
              </Link>
            )}
          </>
        }
      />
      {changingStatus && <StatusDialog member={m} onClose={closeDialog} />}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-lg border border-slate-200 bg-white p-4 lg:col-span-2">
          <dl className="grid gap-4 sm:grid-cols-3">
            <Detail label={f('gender')}>{label('gender', m.gender)}</Detail>
            <Detail label={f('date_of_birth')}>
              {formatDate(m.date_of_birth)}
              {m.age !== null && ` (${t('members.years', { count: m.age })})`}
            </Detail>
            <Detail label={f('marital_status')}>{label('marital', m.marital_status)}</Detail>
            <Detail label={f('phone')}>{m.phone}</Detail>
            <Detail label={f('alt_phone')}>{m.alt_phone}</Detail>
            <Detail label={f('email')}>{m.email}</Detail>
            <Detail label={f('residence')}>{m.residence}</Detail>
            <Detail label={f('occupation')}>{m.occupation}</Detail>
            <Detail label={f('household_id')}>
              {m.household && (
                <Link
                  to={`/households/${m.household.id}`}
                  className="text-brand-700 hover:underline"
                >
                  {m.household.name}
                </Link>
              )}
              {m.household_role && ` (${label('householdRole', m.household_role)})`}
            </Detail>
            <Detail label={f('join_method')}>{label('joinMethod', m.join_method)}</Detail>
            <Detail label={f('join_date')}>{formatDate(m.join_date)}</Detail>
            <Detail label={f('previous_church_id')}>{m.previous_church?.name}</Detail>
            <Detail label={f('baptism_date')}>{formatDate(m.baptism_date)}</Detail>
            <Detail label={f('baptism_place')}>{m.baptism_place}</Detail>
            <Detail label={f('baptized_by')}>{m.baptized_by}</Detail>
          </dl>
          {m.notes && (
            <div className="mt-4">
              <p className="text-xs text-slate-500">{f('notes')}</p>
              <p className="text-sm whitespace-pre-line">{m.notes}</p>
            </div>
          )}
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-3 font-semibold">{t('members.statusHistory')}</h2>
          <ol className="space-y-3">
            {m.status_history.map((h, i) => (
              <li key={i} className="border-l-2 border-slate-200 pl-3 text-sm">
                <p>
                  <span className="font-medium">{label('status', h.to_status)}</span>
                  {h.from_status && (
                    <span className="text-slate-500">
                      {' '}
                      ({t('members.from')} {label('status', h.from_status)})
                    </span>
                  )}
                </p>
                <p className="text-xs text-slate-600">
                  {formatDate(h.effective_date)}
                  {h.changed_by_name && ` · ${h.changed_by_name}`}
                  {h.board_minute_ref && ` · ${t('members.boardMinuteRef')}: ${h.board_minute_ref}`}
                </p>
                {h.reason && <p className="text-xs text-slate-700">{h.reason}</p>}
              </li>
            ))}
          </ol>
        </section>
      </div>

      <MemberAccount member={m} />
      <MemberLeadership memberId={m.id} />
      <MemberBaptism memberId={m.id} />
      <MemberTransfers memberId={m.id} />
      <ChangeHistory id={m.id} />
    </>
  )
}

function ChangeHistory({ id }: { id: number }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const errorMessage = useErrorMessage()
  const history = useMemberHistory(id)

  const value = (field: string, v: unknown): string => {
    if (v === null || v === undefined || v === '') return '—'
    if (field in ENUM_FIELDS) return label(ENUM_FIELDS[field], String(v))
    if (DATE_FIELDS.has(field)) return formatDate(String(v))
    return String(v)
  }

  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 font-semibold">{t('members.changeHistory')}</h2>
      {history.isError && <Alert tone="error">{errorMessage(history.error)}</Alert>}
      {history.data?.length === 0 && (
        <p className="text-sm text-slate-500">{t('members.noChanges')}</p>
      )}
      <ol className="space-y-3">
        {history.data?.map((entry, i) => (
          <li key={i} className="text-sm">
            <p className="text-xs text-slate-600">
              {formatDateTime(entry.occurred_at)} ·{' '}
              {t(`audit.${entry.action}`, { defaultValue: entry.action })}
              {entry.user_name && ` · ${entry.user_name}`}
            </p>
            {entry.action !== 'CREATE' && entry.changes.length > 0 && (
              <ul className="mt-1 pl-4">
                {entry.changes.map((c) => (
                  <li key={c.field}>
                    <span className="text-slate-600">
                      {t(`member.fields.${c.field}`, { defaultValue: c.field })}:
                    </span>{' '}
                    {c.before_label ?? value(c.field, c.before)} →{' '}
                    {c.after_label ?? value(c.field, c.after)}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </section>
  )
}
