import { useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format'
import { useEnumLabel, useEnumOptions } from '../members/labels'
import {
  CONDITIONS,
  DISPOSAL_METHODS,
  useAsset,
  useDepartmentName,
  useRequestDisposal,
  useStepTitles,
  useUpdateAsset,
  type Asset,
  type Disposal,
  type DisposalStepName,
} from './api'
import { AssetFormDialog } from './AssetFormDialog'
import { DisposalStepDialog } from './DisposalStepDialog'
import { AssetStatusPill, DisposalStatusPill, ExpiryBadge } from './parts'

export function AssetPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const asset = useAsset(id)
  if (asset.isError) return <Alert tone="error">{errorMessage(asset.error)}</Alert>
  if (!asset.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <Detail asset={asset.data} />
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm">{children || '—'}</dd>
    </div>
  )
}

/** Old → new value of a history entry, with enum codes translated. */
function useEventValue() {
  const label = useEnumLabel()
  return (type: string, value: string | null) => {
    if (value === null) return '—'
    if (type === 'CONDITION') return label('condition', value)
    if (type === 'STATUS') return label('assetStatus', value)
    if (type === 'EXPIRY_RENEWED') {
      const [date, what] = value.split(' ')
      return `${formatDate(date)} ${label('expiryType', what)}`
    }
    return value
  }
}

function Detail({ asset: a }: { asset: Asset }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const departmentName = useDepartmentName()
  const eventValue = useEventValue()
  const [dialog, setDialog] = useState<'edit' | 'custody' | 'dispose' | null>(null)
  const allowed = new Set(a.allowed)

  return (
    <>
      <PageHeader
        title={a.name}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono">{a.asset_tag}</span>
            <AssetStatusPill status={a.status} />
            <ExpiryBadge asset={a} alertDays={a.expiry_alert_days} />
          </span>
        }
        actions={
          <>
            {allowed.has('edit') && (
              <Button onClick={() => setDialog('edit')}>{t('assets.edit')}</Button>
            )}
            {allowed.has('edit_custody') && (
              <Button onClick={() => setDialog('custody')}>{t('assets.custodyUpdate')}</Button>
            )}
            {allowed.has('dispose') && (
              <Button variant="secondary" onClick={() => setDialog('dispose')}>
                {t('disposals.request')}
              </Button>
            )}
          </>
        }
      />
      <p className="mb-4 text-sm">
        <Link to="/assets" className="text-brand-700 hover:underline">
          ← {t('assets.all')}
        </Link>
      </p>
      {a.status === 'DISPOSED' && <Alert tone="info">{t('assets.disposedNote')}</Alert>}

      <section className="mt-4 rounded-lg border border-slate-200 bg-white p-4">
        <dl className="grid gap-4 sm:grid-cols-3">
          <Row label={t('assets.category')}>{a.category.name}</Row>
          <Row label={t('assets.department')}>{departmentName(a.department)}</Row>
          <Row label={t('assets.location')}>{a.location}</Row>
          <Row label={t('assets.custodian')}>{a.custodian?.name}</Row>
          <Row label={t('assets.condition')}>{label('condition', a.condition)}</Row>
          <Row label={t('assets.quantity')}>{a.quantity}</Row>
          <Row label={t('assets.serialNo')}>{a.serial_no}</Row>
          <Row label={t('assets.acquisitionMethod')}>
            {label('acquisitionMethod', a.acquisition_method)}
          </Row>
          <Row label={t('assets.acquisitionDate')}>{formatDate(a.acquisition_date)}</Row>
          <Row label={t('assets.supplierOrDonor')}>{a.supplier_or_donor}</Row>
          <Row label={t('assets.cost')}>{a.cost !== null && formatMoney(a.cost)}</Row>
          <Row label={t('assets.expiry')}>
            {a.expiry_date && `${label('expiryType', a.expiry_type)}: ${formatDate(a.expiry_date)}`}
          </Row>
          <Row label={t('assets.description')}>{a.description}</Row>
          <Row label={t('transfers.recordedBy')}>{a.created_by_name}</Row>
        </dl>
      </section>

      <DisposalsSection disposals={a.disposals} />

      <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-3 font-semibold">{t('assets.history')}</h2>
        <ol className="space-y-2">
          {a.events.map((e) => (
            <li key={e.id} className="text-sm">
              <span className="text-xs text-slate-500">{formatDate(e.event_date)}</span>{' '}
              <span className="font-medium">{label('assetEvent', e.event_type)}</span>
              {(e.old_value !== null || e.new_value !== null) && e.event_type !== 'CREATED' && (
                <span>
                  : {eventValue(e.event_type, e.old_value)} →{' '}
                  {eventValue(e.event_type, e.new_value)}
                </span>
              )}
              {e.created_by_name && (
                <span className="text-xs text-slate-500"> · {e.created_by_name}</span>
              )}
              {e.note && <p className="text-xs text-slate-700">{e.note}</p>}
            </li>
          ))}
        </ol>
      </section>

      {dialog === 'edit' && <AssetFormDialog asset={a} onClose={() => setDialog(null)} />}
      {dialog === 'custody' && <CustodyDialog asset={a} onClose={() => setDialog(null)} />}
      {dialog === 'dispose' && <DisposeDialog asset={a} onClose={() => setDialog(null)} />}
    </>
  )
}

function DisposalsSection({ disposals }: { disposals: Disposal[] }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const titles = useStepTitles()
  const [step, setStep] = useState<{ disposal: Disposal; step: DisposalStepName } | null>(null)
  if (disposals.length === 0) return null
  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 font-semibold">{t('assets.disposals')}</h2>
      <ul className="space-y-4">
        {disposals.map((d) => (
          <li key={d.id} className="text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{label('disposalMethod', d.method)}</span>
              <DisposalStatusPill status={d.status} />
              <span className="text-xs text-slate-500">
                {formatDateTime(d.requested_at)} · {d.requested_by_name}
              </span>
            </div>
            <p className="text-slate-700">{d.reason}</p>
            <dl className="mt-1 grid gap-2 text-xs text-slate-600 sm:grid-cols-3">
              {d.expected_proceeds !== null && (
                <div>
                  {t('disposals.expectedProceeds')}: {formatMoney(d.expected_proceeds)}
                </div>
              )}
              {d.decided_by_name && (
                <div>
                  {t('disposals.decidedBy')}: {d.decided_by_name}
                  {d.board_minute_ref && ` · ${d.board_minute_ref}`}
                </div>
              )}
              {d.decision_comment && <div>{d.decision_comment}</div>}
              {d.disposal_date && (
                <div>
                  {t('disposals.date')}: {formatDate(d.disposal_date)}
                </div>
              )}
              {d.actual_proceeds !== null && (
                <div>
                  {t('disposals.actualProceeds')}: {formatMoney(d.actual_proceeds)}
                </div>
              )}
              {d.buyer_recipient && (
                <div>
                  {t('disposals.buyer')}: {d.buyer_recipient}
                </div>
              )}
              {d.cancel_reason && <div>{d.cancel_reason}</div>}
            </dl>
            {d.allowed.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {d.allowed.map((s, i) => (
                  <Button
                    key={s}
                    variant={i === 0 ? 'primary' : 'secondary'}
                    onClick={() => setStep({ disposal: d, step: s })}
                  >
                    {titles[s]}
                  </Button>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
      {step && (
        <DisposalStepDialog
          disposal={step.disposal}
          step={step.step}
          onClose={() => setStep(null)}
        />
      )}
    </section>
  )
}

/** The person keeping the asset: condition and location only (with a note). */
function CustodyDialog({ asset: a, onClose }: { asset: Asset; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const update = useUpdateAsset(a.id)
  const conditions = useEnumOptions('condition', CONDITIONS)
  const [form, setForm] = useState({
    condition: a.condition as string,
    location: a.location ?? '',
    note: '',
  })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    try {
      await update.mutateAsync({
        condition: form.condition as (typeof CONDITIONS)[number],
        location: form.location.trim() || null,
        note: form.note.trim() || null,
      })
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('assets.custodyUpdate')} onClose={onClose}>
      <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
        <Select
          label={t('assets.condition')}
          value={form.condition}
          onChange={(e) => setForm({ ...form, condition: e.target.value })}
          options={conditions}
        />
        <TextField
          label={t('assets.location')}
          maxLength={150}
          value={form.location}
          onChange={(e) => setForm({ ...form, location: e.target.value })}
        />
        <TextField
          label={t('assets.note')}
          maxLength={500}
          value={form.note}
          onChange={(e) => setForm({ ...form, note: e.target.value })}
        />
        {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={update.isPending}>
            {update.isPending ? t('common.wait') : t('common.save')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

/** BR-AST-05: ask for a disposal; the Pastor or Head Elder decides. */
function DisposeDialog({ asset: a, onClose }: { asset: Asset; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const request = useRequestDisposal(a.id)
  const methods = useEnumOptions('disposalMethod', DISPOSAL_METHODS)
  const [form, setForm] = useState({ method: '', reason: '', expected: '' })
  const [missing, setMissing] = useState<Set<string>>(new Set())
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = new Set<string>()
    if (!form.method) gaps.add('method')
    if (form.reason.trim().length < 3) gaps.add('reason')
    setMissing(gaps)
    if (gaps.size > 0) return
    try {
      await request.mutateAsync({
        method: form.method as (typeof DISPOSAL_METHODS)[number],
        reason: form.reason.trim(),
        expected_proceeds: form.expected.trim() || null,
      })
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('disposals.request')} onClose={onClose}>
      <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
        <p className="text-sm text-slate-700">{t('disposals.requestHint')}</p>
        <Select
          label={t('disposals.method')}
          placeholder={t('common.choose')}
          value={form.method}
          error={need('method')}
          onChange={(e) => setForm({ ...form, method: e.target.value })}
          options={methods}
        />
        <TextArea
          label={t('disposals.reason')}
          maxLength={500}
          value={form.reason}
          error={need('reason')}
          onChange={(e) => setForm({ ...form, reason: e.target.value })}
        />
        <TextField
          label={t('disposals.expectedProceeds')}
          inputMode="decimal"
          value={form.expected}
          onChange={(e) => setForm({ ...form, expected: e.target.value })}
        />
        {request.isError && <Alert tone="error">{errorMessage(request.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={request.isPending}>
            {request.isPending ? t('common.wait') : t('disposals.request')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
