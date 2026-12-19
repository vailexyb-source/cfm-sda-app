import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { EmptyState } from '../../components/ui/EmptyState'
import { DateRangeFields, FilterBar, RangePresets } from '../../components/ui/FilterBar'
import { SegmentedControl } from '../../components/ui/SegmentedControl'
import { Select } from '../../components/ui/Select'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { presetRange } from '../../lib/periods'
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

const thisYear = () => presetRange('thisYear')

/** The filter card (with the downloads at its end) and the report under it. */
function ReportScreen({
  source,
  fields,
  columns,
  footer,
  empty,
}: {
  source: ListSource | null
  fields: ReactNode
  columns?: string
  footer?: ReactNode
  empty?: ReactNode
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const report = useListReport(source ?? { kind: 'own', query: {} }, source !== null)
  return (
    <>
      <FilterBar
        columns={columns}
        footer={footer}
        actions={
          source && (
            <ListDownloads
              source={source}
              name={report.data?.report ?? 'ripoti'}
              disabled={!report.data}
            />
          )
        }
      >
        {fields}
      </FilterBar>
      {source === null ? (
        empty
      ) : (
        <>
          {report.isError && <Alert tone="error">{errorMessage(report.error)}</Alert>}
          {report.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
          {report.data && <ListReportView report={report.data} />}
        </>
      )}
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
  const register = type === 'register'
  const source: ListSource = register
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
      <ReportScreen
        source={source}
        columns="lg:grid-cols-3"
        footer={!register && <RangePresets value={period} onChange={setPeriod} />}
        fields={
          <>
            <Select
              label={t('reports.lists.type')}
              value={type}
              options={MEMBERSHIP_REPORTS.map((value) => ({
                value,
                label: t(`reports.lists.membership.${value}`),
              }))}
              onChange={(e) => setType(e.target.value as MembershipReport)}
            />
            {register ? (
              <Select
                label={t('reports.lists.status')}
                value={status}
                options={statuses}
                onChange={(e) => setStatus(e.target.value as MemberStatus)}
              />
            ) : (
              <DateRangeFields value={period} onChange={setPeriod} />
            )}
          </>
        }
      />
    </>
  )
}

/** Ripoti za mali: register with totals, expiring, disposed (BR-RPT-11, BR-AST-07). */
export function AssetReportsPage() {
  const { t } = useTranslation()
  const [type, setType] = useState<AssetReport>('register')
  const [period, setPeriod] = useState(thisYear)
  const disposed = type === 'disposed'
  const source: ListSource = disposed
    ? {
        kind: 'assets',
        query: { type, date_from: period.from || undefined, date_to: period.to || undefined },
      }
    : { kind: 'assets', query: { type } }

  return (
    <>
      <PageHeader title={t('reports.lists.assetTitle')} subtitle={t('reports.lists.explain')} />
      <ReportScreen
        source={source}
        columns="lg:grid-cols-3"
        footer={disposed && <RangePresets value={period} onChange={setPeriod} />}
        fields={
          <>
            <Select
              label={t('reports.lists.type')}
              value={type}
              options={ASSET_REPORTS.map((value) => ({
                value,
                label: t(`reports.lists.assets.${value}`),
              }))}
              onChange={(e) => setType(e.target.value as AssetReport)}
            />
            {disposed && <DateRangeFields value={period} onChange={setPeriod} />}
          </>
        }
      />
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
      <ReportScreen
        source={
          chosen && {
            kind: 'giving',
            query: {
              ...chosen,
              date_from: period.from || undefined,
              date_to: period.to || undefined,
            },
          }
        }
        columns="lg:grid-cols-[13rem_minmax(16rem,1fr)_11rem_11rem]"
        footer={
          <RangePresets
            value={period}
            onChange={setPeriod}
            presets={['thisMonth', 'thisYear', 'lastYear']}
          />
        }
        empty={
          <EmptyState title={t('reports.lists.chooseGiverTitle')}>
            {t('reports.lists.chooseGiver')}
          </EmptyState>
        }
        fields={
          <>
            <SegmentedControl
              label={t('reports.lists.giver')}
              value={kind}
              options={[
                { value: 'member', label: t('reports.lists.giverMember') },
                { value: 'household', label: t('reports.lists.giverHousehold') },
              ]}
              onChange={(next) => {
                setKind(next)
                choose(null)
              }}
            />
            {kind === 'member' ? (
              <MemberPicker
                label={t('reports.lists.member')}
                statuses={ANY_STATUS}
                value={
                  memberId && member.data
                    ? {
                        id: memberId,
                        name: member.data.full_name,
                        member_no: member.data.member_no,
                      }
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
            <DateRangeFields value={period} onChange={setPeriod} />
          </>
        }
      />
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
      <ReportScreen
        source={{
          kind: 'own',
          query: { date_from: period.from || undefined, date_to: period.to || undefined },
        }}
        columns="lg:grid-cols-2"
        footer={<RangePresets value={period} onChange={setPeriod} />}
        fields={<DateRangeFields value={period} onChange={setPeriod} />}
      />
    </>
  )
}
