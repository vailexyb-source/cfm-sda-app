import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { todayIso } from '../../lib/format'
import { useEnumOptions } from '../members/labels'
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
