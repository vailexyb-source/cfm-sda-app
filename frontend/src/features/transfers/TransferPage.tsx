import { useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, todayIso } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { StatusBadge } from '../members/StatusBadge'
import { churchName, downloadLetter, useTransfer, useTransferStep, type Transfer } from './api'
import { TransferStatusPill } from './parts'

type Step = 'approve' | 'send_letter' | 'complete' | 'reject' | 'cancel'

export function TransferPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const transfer = useTransfer(id)
  if (transfer.isError) return <Alert tone="error">{errorMessage(transfer.error)}</Alert>
  if (!transfer.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <Detail transfer={transfer.data} />
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm">{children || '—'}</dd>
    </div>
  )
}

function Detail({ transfer: x }: { transfer: Transfer }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const errorMessage = useErrorMessage()
  const canReadMembers = useCan('members.read')
  const [step, setStep] = useState<Step | null>(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState<unknown>(null)
  const allowed = new Set(x.allowed)
  const out = x.direction === 'OUT'

  const letter = async () => {
    setDownloading(true)
    setDownloadError(null)
    try {
      await downloadLetter(x)
    } catch (error) {
      setDownloadError(error)
    } finally {
      setDownloading(false)
    }
  }

  const buttons: [Step, string][] = [
    ['approve', t('transfers.approve')],
    ['send_letter', t('transfers.sendLetter')],
    ['complete', out ? t('transfers.completeOut') : t('transfers.completeIn')],
    ['reject', t('transfers.reject')],
    ['cancel', t('transfers.cancel')],
  ]

  return (
    <>
      <PageHeader
        title={t(out ? 'transfers.titleOut' : 'transfers.titleIn', { name: x.member_name })}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <TransferStatusPill status={x.status} />
            {x.letter_no && <span className="font-mono">{x.letter_no}</span>}
          </span>
        }
        actions={
          <>
            {buttons
              .filter(([s]) => allowed.has(s))
              .map(([s, text], i) => (
                <Button
                  key={s}
                  variant={i === 0 ? 'primary' : 'secondary'}
                  onClick={() => setStep(s)}
                >
                  {text}
                </Button>
              ))}
            {allowed.has('letter') && (
              <Button variant="secondary" disabled={downloading} onClick={() => void letter()}>
                {downloading ? t('common.wait') : t('transfers.letter')}
              </Button>
            )}
          </>
        }
      />
      <p className="mb-4 text-sm">
        <Link to="/transfers" className="text-brand-700 hover:underline">
          ← {t('transfers.all')}
        </Link>
      </p>
      {downloadError !== null && <Alert tone="error">{errorMessage(downloadError)}</Alert>}
      {x.status === 'BOARD_APPROVED' && <Alert tone="info">{t('transfers.stillActive')}</Alert>}

      <section className="mt-4 rounded-lg border border-slate-200 bg-white p-4">
        <dl className="grid gap-4 sm:grid-cols-3">
          <Row label={t('transfers.member')}>
            <span className="flex flex-wrap items-center gap-2">
              {canReadMembers ? (
                <Link to={`/members/${x.member_id}`} className="text-brand-700 hover:underline">
                  {x.member_name}
                </Link>
              ) : (
                x.member_name
              )}
              <StatusBadge status={x.member_status} />
            </span>
          </Row>
          <Row label={t('transfers.direction')}>{label('direction', x.direction)}</Row>
          <Row label={out ? t('transfers.toChurch') : t('transfers.fromChurch')}>
            {churchName(x.other_church)}
          </Row>
          <Row label={t('transfers.requestDate')}>{formatDate(x.request_date)}</Row>
          <Row label={t('transfers.boardVoteDate')}>{formatDate(x.board_vote_date)}</Row>
          <Row label={t('members.boardMinuteRef')}>{x.board_minute_ref}</Row>
          <Row label={t('transfers.letterNo')}>{x.letter_no}</Row>
          <Row label={t('transfers.letterDate')}>{formatDate(x.letter_date)}</Row>
          <Row label={t('transfers.completedDate')}>{formatDate(x.completed_date)}</Row>
          <Row label={t('transfers.reason')}>{x.reason}</Row>
          {x.close_reason && <Row label={t('transfers.closeReason')}>{x.close_reason}</Row>}
          <Row label={t('transfers.recordedBy')}>{x.created_by_name}</Row>
        </dl>
      </section>

      {step && <StepDialog transfer={x} step={step} onClose={() => setStep(null)} />}
    </>
  )
}

function StepDialog({
  transfer: x,
  step,
  onClose,
}: {
  transfer: Transfer
  step: Step
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const change = useTransferStep(x.id)
  const out = x.direction === 'OUT'
  const [form, setForm] = useState({
    date: todayIso(),
    minute: '',
    reason: '',
    letterNo: '',
    letterDate: '',
  })
  const [missing, setMissing] = useState<Set<string>>(new Set())
  const set = (field: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [field]: e.target.value })
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)

  const titles: Record<Step, string> = {
    approve: t('transfers.approve'),
    send_letter: t('transfers.sendLetter'),
    complete: out ? t('transfers.completeOut') : t('transfers.completeIn'),
    reject: t('transfers.reject'),
    cancel: t('transfers.cancel'),
  }
  const dateLabels: Partial<Record<Step, string>> = {
    approve: t('transfers.boardVoteDate'),
    send_letter: t('transfers.letterDate'),
    complete: out ? t('transfers.confirmedDate') : t('transfers.votedInDate'),
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = new Set<string>()
    if (step in dateLabels && !form.date) gaps.add('date')
    if (step === 'approve' && !form.minute.trim()) gaps.add('minute')
    if ((step === 'reject' || step === 'cancel') && form.reason.trim().length < 3)
      gaps.add('reason')
    setMissing(gaps)
    if (gaps.size > 0) return
    const minute = form.minute.trim() || null
    try {
      if (step === 'approve')
        await change.mutateAsync({
          step,
          body: { board_vote_date: form.date, board_minute_ref: form.minute.trim() },
        })
      else if (step === 'send_letter')
        await change.mutateAsync({ step, body: { letter_date: form.date } })
      else if (step === 'complete')
        await change.mutateAsync({
          step,
          body: {
            completed_date: form.date,
            board_minute_ref: minute,
            letter_no: out ? null : form.letterNo.trim() || null,
            letter_date: out ? null : form.letterDate || null,
          },
        })
      else
        await change.mutateAsync({
          step,
          body: { reason: form.reason.trim(), board_minute_ref: minute },
        })
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={titles[step]} onClose={onClose}>
      <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
        <p className="text-sm text-slate-700">
          {t(`transfers.explainStep.${step}${step === 'complete' ? x.direction : ''}`, {
            name: x.member_name,
          })}
        </p>
        {dateLabels[step] && (
          <TextField
            label={dateLabels[step]!}
            type="date"
            max={todayIso()}
            value={form.date}
            error={need('date')}
            onChange={set('date')}
          />
        )}
        {step === 'complete' && !out && (
          <div className="grid grid-cols-2 gap-3">
            <TextField
              label={t('transfers.theirLetterNo')}
              maxLength={40}
              value={form.letterNo}
              onChange={set('letterNo')}
            />
            <TextField
              label={t('transfers.theirLetterDate')}
              type="date"
              max={todayIso()}
              value={form.letterDate}
              onChange={set('letterDate')}
            />
          </div>
        )}
        {(step === 'reject' || step === 'cancel') && (
          <TextArea
            label={t('receipts.reason')}
            maxLength={500}
            value={form.reason}
            error={need('reason')}
            onChange={set('reason')}
          />
        )}
        {step !== 'send_letter' && step !== 'cancel' && !(step === 'complete' && out) && (
          <TextField
            label={t('members.boardMinuteRef')}
            maxLength={60}
            value={form.minute}
            error={need('minute')}
            onChange={set('minute')}
          />
        )}
        {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={change.isPending}>
            {change.isPending ? t('common.wait') : titles[step]}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
