import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { todayIso } from '../../lib/format'
import { useHouseholdChoices, useMember, type MembershipStatus } from '../members/api'
import { useEnumOptions } from '../members/labels'
import { MemberPicker } from '../members/MemberPicker'
import { ListDownloads, ListReportView } from './ListReportView'
import {
  ASSET_REPORTS,
  MEMBER_STATUSES,
  MEMBERSHIP_REPORTS,
  useListReport,
  type AssetReport,
  type ListSource,
  type MembershipReport,
  type MemberStatus,
} from './lists'

function thisYear() {
  const year = todayIso().slice(0, 4)
  return { from: `${year}-01-01`, to: `${year}-12-31` }
}

function Period({
  value,
  onChange,
}: {
  value: { from: string; to: string }
  onChange: (next: { from: string; to: string }) => void
}) {
  const { t } = useTranslation()
  return (
    <>
      <div className="w-44">
        <TextField
          type="date"
          label={t('reports.lists.from')}
          value={value.from}
          onChange={(e) => onChange({ ...value, from: e.target.value })}
        />
      </div>
      <div className="w-44">
        <TextField
          type="date"
          label={t('reports.lists.to')}
          value={value.to}
          onChange={(e) => onChange({ ...value, to: e.target.value })}
        />
      </div>
    </>
  )
}

function Body({ source }: { source: ListSource }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const report = useListReport(source)
  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <ListDownloads
          source={source}
          name={report.data?.report ?? 'ripoti'}
          disabled={!report.data}
        />
      </div>
      {report.isError && <Alert tone="error">{errorMessage(report.error)}</Alert>}
      {report.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {report.data && <ListReportView report={report.data} />}
    </>
  )
}

/** Ripoti za washiriki: register, statistics, baptisms, transfers, deaths (BR-RPT-09). */
export function MembershipReportsPage() {
  const { t } = useTranslation()
  const [type, setType] = useState<MembershipReport>('stats')
  const [status, setStatus] = useState<MemberStatus>('ACTIVE')
  const [period, setPeriod] = useState(thisYear)
  const statuses = useEnumOptions('status', MEMBER_STATUSES)
  const source: ListSource =
    type === 'register'
      ? { kind: 'membership', query: { type, status } }
      : {
          kind: 'membership',
          query: { type, date_from: period.from || undefined, date_to: period.to || undefined },
        }

  return (
    <>
      <PageHeader
        title={t('reports.lists.membershipTitle')}
        subtitle={t('reports.lists.explain')}
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-56">
          <Select
            label={t('reports.lists.type')}
            value={type}
            options={MEMBERSHIP_REPORTS.map((value) => ({
              value,
              label: t(`reports.lists.membership.${value}`),
            }))}
            onChange={(e) => setType(e.target.value as MembershipReport)}
          />
        </div>
        {type === 'register' ? (
          <div className="w-56">
            <Select
              label={t('reports.lists.status')}
              value={status}
              options={statuses}
              onChange={(e) => setStatus(e.target.value as MemberStatus)}
            />
          </div>
        ) : (
          <Period value={period} onChange={setPeriod} />
        )}
      </div>
      <Body source={source} />
    </>
  )
}

/** Ripoti za mali: register with totals, expiring, disposed (BR-RPT-11, BR-AST-07). */
export function AssetReportsPage() {
  const { t } = useTranslation()
  const [type, setType] = useState<AssetReport>('register')
  const [period, setPeriod] = useState(thisYear)
  const source: ListSource =
    type === 'disposed'
      ? {
          kind: 'assets',
          query: { type, date_from: period.from || undefined, date_to: period.to || undefined },
        }
      : { kind: 'assets', query: { type } }

  return (
    <>
      <PageHeader title={t('reports.lists.assetTitle')} subtitle={t('reports.lists.explain')} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-64">
          <Select
            label={t('reports.lists.type')}
            value={type}
            options={ASSET_REPORTS.map((value) => ({
              value,
              label: t(`reports.lists.assets.${value}`),
            }))}
            onChange={(e) => setType(e.target.value as AssetReport)}
          />
        </div>
        {type === 'disposed' && <Period value={period} onChange={setPeriod} />}
      </div>
      <Body source={source} />
    </>
  )
}

type GiverKind = 'member' | 'household'
// A statement is wanted for members who left too (a deceased member's family, an audit).
const ANY_STATUS = [...MEMBER_STATUSES] as MembershipStatus[]

/** Taarifa ya michango (BR-RPT-06): one member's or one household's giving in a period.
 * The giver is kept in the address (?member_id= or ?household_id=), so the member and
 * household pages link straight to it. Confidential: giving.read for the whole church. */
export function GivingStatementPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const memberId = Number(params.get('member_id')) || null
  const householdId = Number(params.get('household_id')) || null
  const [kind, setKind] = useState<GiverKind>(householdId ? 'household' : 'member')
  const [period, setPeriod] = useState(thisYear)
  const member = useMember(memberId ?? 0, memberId !== null)
  const households = useHouseholdChoices()
  const chosen =
    kind === 'member'
      ? memberId
        ? { member_id: memberId }
        : null
      : householdId
        ? { household_id: householdId }
        : null

  function choose(next: { member_id?: number; household_id?: number } | null) {
    const query = new URLSearchParams()
    if (next?.member_id) query.set('member_id', String(next.member_id))
    if (next?.household_id) query.set('household_id', String(next.household_id))
    setParams(query, { replace: true })
  }

  return (
    <>
      <PageHeader
        title={t('reports.lists.givingTitle')}
        subtitle={t('reports.lists.givingExplain')}
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-44">
          <Select
            label={t('reports.lists.giver')}
            value={kind}
            options={[
              { value: 'member', label: t('reports.lists.giverMember') },
              { value: 'household', label: t('reports.lists.giverHousehold') },
            ]}
            onChange={(e) => {
              setKind(e.target.value as GiverKind)
              choose(null)
            }}
          />
        </div>
        <div className="w-72">
          {kind === 'member' ? (
            <MemberPicker
              label={t('reports.lists.member')}
              statuses={ANY_STATUS}
              value={
                memberId && member.data
                  ? { id: memberId, name: member.data.full_name, member_no: member.data.member_no }
                  : null
              }
              onChange={(m) => choose(m ? { member_id: m.id } : null)}
            />
          ) : (
            <Select
              label={t('reports.lists.household')}
              placeholder={t('reports.lists.chooseHousehold')}
              value={householdId ? String(householdId) : ''}
              options={(households.data?.items ?? []).map((h) => ({
                value: String(h.id),
                label: h.name,
              }))}
              onChange={(e) =>
                choose(e.target.value ? { household_id: Number(e.target.value) } : null)
              }
            />
          )}
        </div>
        <Period value={period} onChange={setPeriod} />
      </div>
      {chosen ? (
        <Body
          source={{
            kind: 'giving',
            query: {
              ...chosen,
              date_from: period.from || undefined,
              date_to: period.to || undefined,
            },
          }}
        />
      ) : (
        <p className="text-sm text-slate-600">{t('reports.lists.chooseGiver')}</p>
      )}
    </>
  )
}

/** Michango yangu (BRS §8.3 Q3): the signed-in member's own giving, nobody else's. */
export function MyGivingPage() {
  const { t } = useTranslation()
  const [period, setPeriod] = useState(thisYear)
  return (
    <>
      <PageHeader
        title={t('reports.lists.myGivingTitle')}
        subtitle={t('reports.lists.myGivingExplain')}
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Period value={period} onChange={setPeriod} />
      </div>
      <Body
        source={{
          kind: 'own',
          query: { date_from: period.from || undefined, date_to: period.to || undefined },
        }}
      />
    </>
  )
}
