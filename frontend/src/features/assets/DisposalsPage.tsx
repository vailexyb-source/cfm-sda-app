import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import {
  useDisposals,
  useStepTitles,
  type Disposal,
  type DisposalStatus,
  type DisposalStepName,
} from './api'
import { DisposalStepDialog } from './DisposalStepDialog'
import { DisposalStatusPill } from './parts'

type View = 'open' | 'done'

/** Disposals waiting for a step, and those completed in a period (BR-AST-05, BR-AST-07). */
export function DisposalsPage() {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const errorMessage = useErrorMessage()
  const titles = useStepTitles()
  const [view, setView] = useState<View>('open')
  const [period, setPeriod] = useState({ from: `${todayIso().slice(0, 4)}-01-01`, to: '' })
  const [step, setStep] = useState<{ disposal: Disposal; step: DisposalStepName } | null>(null)
  const open: DisposalStatus[] = ['REQUESTED', 'APPROVED']
  const disposals = useDisposals(
    view === 'open'
      ? { status: open }
      : {
          status: ['COMPLETED'],
          date_from: period.from || undefined,
          date_to: period.to || undefined,
        },
  )
  const proceeds = (disposals.data ?? []).reduce((s, d) => s + Number(d.actual_proceeds ?? 0), 0)

  return (
    <>
      <PageHeader title={t('disposals.title')} subtitle={t('disposals.explain')} />
      <p className="mb-4 text-sm">
        <Link to="/assets" className="text-brand-700 hover:underline">
          ← {t('assets.all')}
        </Link>
      </p>
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <Select
          label={t('disposals.show')}
          value={view}
          onChange={(e) => setView(e.target.value as View)}
          options={[
            { value: 'open', label: t('disposals.inProgress') },
            { value: 'done', label: t('disposals.completedInPeriod') },
          ]}
        />
        {view === 'done' && (
          <>
            <TextField
              label={t('baptisms.from')}
              type="date"
              value={period.from}
              onChange={(e) => setPeriod({ ...period, from: e.target.value })}
            />
            <TextField
              label={t('baptisms.to')}
              type="date"
              value={period.to}
              onChange={(e) => setPeriod({ ...period, to: e.target.value })}
            />
          </>
        )}
      </div>
      {disposals.isError && <Alert tone="error">{errorMessage(disposals.error)}</Alert>}
      {disposals.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('assets.tag')}</th>
                <th className="px-3 py-2">{t('disposals.method')}</th>
                <th className="px-3 py-2">{t('disposals.reason')}</th>
                <th className="px-3 py-2">{t('assets.status')}</th>
                <th className="px-3 py-2">{t('disposals.date')}</th>
                <th className="px-3 py-2 text-right">{t('disposals.actualProceeds')}</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {disposals.data.map((d) => (
                <tr key={d.id} className="border-t border-slate-100 align-top">
                  <td className="px-3 py-2">
                    <Link
                      to={`/assets/${d.asset_id}`}
                      className="text-brand-700 font-medium underline"
                    >
                      {d.asset_name}
                    </Link>
                    <div className="font-mono text-xs text-slate-500">{d.asset_tag}</div>
                  </td>
                  <td className="px-3 py-2">{label('disposalMethod', d.method)}</td>
                  <td className="px-3 py-2">{d.reason}</td>
                  <td className="px-3 py-2">
                    <DisposalStatusPill status={d.status} />
                  </td>
                  <td className="px-3 py-2">{formatDate(d.disposal_date)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {formatMoney(d.actual_proceeds)}
                  </td>
                  <td className="space-x-2 px-3 py-2 text-right whitespace-nowrap">
                    {d.allowed.map((s) => (
                      <Button
                        key={s}
                        variant="secondary"
                        onClick={() => setStep({ disposal: d, step: s })}
                      >
                        {titles[s]}
                      </Button>
                    ))}
                  </td>
                </tr>
              ))}
              {disposals.data.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                    {t('disposals.none')}
                  </td>
                </tr>
              )}
            </tbody>
            {view === 'done' && (
              <tfoot>
                <tr className="border-t border-slate-200 bg-slate-50 font-medium">
                  <td colSpan={5} className="px-3 py-2">
                    {t('disposals.total', { count: disposals.data.length })}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatMoney(proceeds)}</td>
                  <td />
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
      {step && (
        <DisposalStepDialog
          disposal={step.disposal}
          step={step.step}
          onClose={() => setStep(null)}
        />
      )}
    </>
  )
}
