import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatMoney } from '../../lib/format'
import { useGivers } from '../receipts/api'
import { ConfirmDialog } from '../users/parts'
import {
  choiceValue,
  parseChoice,
  useChangeImport,
  useFinishImport,
  useImport,
  type GiverChoice,
  type ImportDetail,
  type ImportGiver,
  type ImportProblem,
  type ImportWeek,
} from './api'

export function ImportPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const job = useImport(id)
  if (job.isError) return <Alert tone="error">{errorMessage(job.error)}</Alert>
  if (!job.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <Review job={job.data} />
}

function Review({ job }: { job: ImportDetail }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const change = useChangeImport(job.id)
  const finish = useFinishImport(job.id)
  const [confirming, setConfirming] = useState<'commit' | 'discard' | null>(null)
  const close = useCallback(() => setConfirming(null), [])
  const blocking = job.problems.filter((p) => p.blocking)
  const warnings = job.problems.filter((p) => !p.blocking)
  const staged = job.status === 'STAGED'
  const names = Object.fromEntries(
    job.categories.map((c) => [c.code, c.name_sw] as [string, string]),
  )

  return (
    <>
      <PageHeader
        title={job.file_name}
        subtitle={t('imports.summary', {
          status: t(`imports.statuses.${job.status}`),
          weeks: job.weeks,
          receipts: job.receipts,
          total: formatMoney(job.total),
        })}
        actions={
          staged && (
            <div className="flex gap-2">
              <Button variant="secondary" onClick={() => setConfirming('discard')}>
                {t('imports.discard')}
              </Button>
              <Button disabled={blocking.length > 0} onClick={() => setConfirming('commit')}>
                {t('imports.commit')}
              </Button>
            </div>
          )
        }
      />
      <p className="mb-4 text-sm">
        <Link className="text-brand-700 underline" to="/settings/imports">
          {t('imports.all')}
        </Link>
      </p>
      {confirming && (
        <ConfirmDialog
          title={t(confirming === 'commit' ? 'imports.commit' : 'imports.discard')}
          text={t(confirming === 'commit' ? 'imports.commitExplain' : 'imports.discardExplain', {
            weeks: job.weeks,
            receipts: job.receipts,
          })}
          confirm={t(confirming === 'commit' ? 'imports.commit' : 'imports.discard')}
          busy={finish.isPending}
          onConfirm={() => finish.mutate(confirming, { onSuccess: close })}
          onClose={close}
        >
          {finish.isError && <Alert tone="error">{errorMessage(finish.error)}</Alert>}
        </ConfirmDialog>
      )}
      {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}

      {job.status === 'COMMITTED' && (
        <Alert tone="success">
          <p>{t('imports.committed')}</p>
          <ul className="mt-1 list-disc pl-5">
            {job.batch_ids.map((batchId) => (
              <li key={batchId}>
                <Link className="underline" to={`/receipts/${batchId}`}>
                  {t('imports.batch', { id: batchId })}
                </Link>
              </li>
            ))}
          </ul>
        </Alert>
      )}
      {job.status === 'DISCARDED' && <Alert tone="info">{t('imports.discarded')}</Alert>}

      {staged && (
        <>
          <Problems problems={blocking} tone="error" title={t('imports.blocking')} />
          <Problems problems={warnings} tone="warning" title={t('imports.warnings')} />
          {job.empty_weeks > 0 && (
            <p className="mb-3 text-sm text-slate-600">
              {t('imports.emptyWeeks', { count: job.empty_weeks })}
            </p>
          )}
          <h2 className="mt-4 mb-2 font-medium">{t('imports.weeksTitle')}</h2>
          <div className="mb-6 space-y-3">
            {job.weeks_detail.map((week) => (
              <Week
                key={week.key}
                week={week}
                names={names}
                busy={change.isPending}
                onChange={(patch) => change.mutate({ weeks: [{ key: week.key, ...patch }] })}
              />
            ))}
          </div>
          <h2 className="mb-1 font-medium">{t('imports.giversTitle')}</h2>
          <p className="mb-2 text-sm text-slate-600">{t('imports.giversExplain')}</p>
          <Givers
            givers={job.givers.filter((g) => g.rows > 0)}
            onChoose={(key, choice) => change.mutate({ givers: [{ key, choice }] })}
          />
        </>
      )}
    </>
  )
}

function Problems({
  problems,
  tone,
  title,
}: {
  problems: ImportProblem[]
  tone: 'error' | 'warning'
  title: string
}) {
  const { t, i18n } = useTranslation()
  if (problems.length === 0) return null
  return (
    <Alert tone={tone}>
      <p className="font-medium">{title}</p>
      <ul className="mt-1 list-disc pl-5">
        {problems.map((p, i) => (
          <li key={i}>
            {i18n.exists(`imports.problems.${p.code}`) ? t(`imports.problems.${p.code}`) : p.code}
            <span className="ml-1 text-xs opacity-80">({p.message})</span>
          </li>
        ))}
      </ul>
    </Alert>
  )
}

function Week({
  week,
  names,
  busy,
  onChange,
}: {
  week: ImportWeek
  names: Record<string, string>
  busy: boolean
  onChange: (patch: { include?: boolean; week_date?: string }) => void
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const codes = week.totals.map((total) => total.code)
  const label = t('imports.weekOf', { sheet: week.sheet, row: week.row })
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
      <div className="flex flex-wrap items-end gap-4">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={week.include}
            disabled={busy}
            onChange={(e) => onChange({ include: e.target.checked })}
          />
          <span className="font-medium">{label}</span>
        </label>
        <span className="text-slate-600">
          {t('imports.asWritten')}: {week.date_text ?? '—'}
        </span>
        <label className="flex items-center gap-2">
          {t('imports.weekDate')}
          <input
            type="date"
            className="rounded border border-slate-300 px-2 py-1"
            aria-label={t('imports.weekDateOf', { week: label })}
            defaultValue={week.week_date ?? ''}
            disabled={busy || !week.include}
            onBlur={(e) => {
              if (e.target.value && e.target.value !== week.week_date) {
                onChange({ week_date: e.target.value })
              }
            }}
          />
        </label>
        <span>
          {t('imports.rowsTotal', { count: week.receipts, total: formatMoney(week.total) })}
        </span>
        <Button variant="link" onClick={() => setOpen(!open)}>
          {open ? t('imports.hideRows') : t('imports.showRows')}
        </Button>
      </div>
      <table className="mt-2 text-xs">
        <thead>
          <tr className="text-left text-slate-600">
            <th className="pr-3">{t('imports.category')}</th>
            <th className="pr-3 text-right">{t('imports.imported')}</th>
            <th className="pr-3 text-right">{t('imports.workbookTotal')}</th>
            <th className="text-right">{t('imports.difference')}</th>
          </tr>
        </thead>
        <tbody>
          {week.totals.map((total) => (
            <tr key={total.code} className={Number(total.difference) ? 'text-red-700' : ''}>
              <td className="pr-3">{names[total.code] ?? total.code}</td>
              <td className="pr-3 text-right">{formatMoney(total.imported)}</td>
              <td className="pr-3 text-right">
                {total.workbook == null ? '—' : formatMoney(total.workbook)}
              </td>
              <td className="text-right">{formatMoney(total.difference)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {open && (
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full text-xs">
            <thead className="bg-slate-100 text-left">
              <tr>
                <th className="px-2 py-1">{t('imports.sheetRow')}</th>
                <th className="px-2 py-1">{t('imports.name')}</th>
                <th className="px-2 py-1">{t('imports.receiptNo')}</th>
                {codes.map((code) => (
                  <th key={code} className="px-2 py-1 text-right">
                    {names[code] ?? code}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {week.rows.map((row) => (
                <tr key={row.row} className="border-t border-slate-100">
                  <td className="px-2 py-1">{row.row}</td>
                  <td className="px-2 py-1">{row.name ?? '—'}</td>
                  <td className="px-2 py-1">{row.receipt_no ?? '—'}</td>
                  {codes.map((code) => (
                    <td key={code} className="px-2 py-1 text-right">
                      {row.amounts[code] ? formatMoney(row.amounts[code]) : ''}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function Givers({
  givers,
  onChoose,
}: {
  givers: ImportGiver[]
  onChoose: (key: string, choice: GiverChoice) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-100 text-left text-slate-700">
          <tr>
            <th className="px-3 py-2">{t('imports.nameInWorkbook')}</th>
            <th className="px-3 py-2 text-right">{t('imports.receipts')}</th>
            <th className="px-3 py-2 text-right">{t('imports.total')}</th>
            <th className="px-3 py-2">{t('imports.who')}</th>
          </tr>
        </thead>
        <tbody>
          {givers.map((giver) => (
            <GiverRow key={giver.key} giver={giver} onChoose={onChoose} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

function GiverRow({
  giver,
  onChoose,
}: {
  giver: ImportGiver
  onChoose: (key: string, choice: GiverChoice) => void
}) {
  const { t } = useTranslation()
  const [searching, setSearching] = useState(false)
  const [text, setText] = useState('')
  const found = useGivers(searching ? text : '')
  const name = giver.name || t('imports.noName')
  return (
    <tr className="border-t border-slate-100 align-top">
      <td className="px-3 py-2">
        {name}
        {giver.automatic && (
          <span className="ml-2 rounded bg-green-100 px-1 text-xs text-green-800">
            {t('imports.exact')}
          </span>
        )}
      </td>
      <td className="px-3 py-2 text-right">{giver.rows}</td>
      <td className="px-3 py-2 text-right">{formatMoney(giver.total)}</td>
      <td className="px-3 py-2">
        <select
          aria-label={t('imports.whoIs', { name })}
          className="rounded border border-slate-300 px-2 py-1"
          value={choiceValue(giver.choice)}
          onChange={(e) => onChoose(giver.key, parseChoice(e.target.value))}
        >
          {giver.suggestions.map((s) => (
            <option key={`${s.giver_type}:${s.id}`} value={`${s.giver_type}:${s.id}`}>
              {t(s.giver_type === 'MEMBER' ? 'imports.member' : 'imports.household', {
                name: s.name,
              })}
              {s.detail ? ` · ${s.detail}` : ''}
            </option>
          ))}
          <option value="VISITOR">{t('imports.visitor')}</option>
          <option value="ANONYMOUS">{t('imports.anonymous')}</option>
        </select>
        <Button variant="link" className="ml-2" onClick={() => setSearching(!searching)}>
          {t('imports.search')}
        </Button>
        {searching && (
          <div className="mt-1">
            <input
              className="w-56 rounded border border-slate-300 px-2 py-1"
              aria-label={t('imports.searchFor', { name })}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <ul className="mt-1">
              {(found.data ?? []).map((g) => (
                <li key={`${g.giver_type}-${g.id}`}>
                  <Button
                    variant="link"
                    onClick={() => {
                      onChoose(
                        giver.key,
                        g.giver_type === 'MEMBER'
                          ? { giver_type: 'MEMBER', member_id: g.id }
                          : { giver_type: 'HOUSEHOLD', household_id: g.id },
                      )
                      setSearching(false)
                      setText('')
                    }}
                  >
                    {g.name}
                    {g.detail ? ` · ${g.detail}` : ''}
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </td>
    </tr>
  )
}
