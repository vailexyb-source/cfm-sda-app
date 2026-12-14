import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { todayIso } from '../../lib/format'
import { useDisposalStep, useStepTitles, type Disposal, type DisposalStepName } from './api'

/** BR-AST-05: approve (board minute), reject (comment), complete (date, proceeds,
 * buyer or recipient) or withdraw (reason). */
export function DisposalStepDialog({
  disposal: d,
  step,
  onClose,
}: {
  disposal: Disposal
  step: DisposalStepName
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const change = useDisposalStep(d.id)
  const titles = useStepTitles()
  const [form, setForm] = useState({
    minute: '',
    comment: '',
    date: todayIso(),
    proceeds: '',
    buyer: '',
    reason: '',
  })
  const [missing, setMissing] = useState<Set<string>>(new Set())
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)
  const set = (field: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [field]: e.target.value })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = new Set<string>()
    if (step === 'approve' && !form.minute.trim()) gaps.add('minute')
    if (step === 'reject' && !form.comment.trim()) gaps.add('comment')
    if (step === 'complete' && !form.date) gaps.add('date')
    if (step === 'complete' && d.method === 'SALE' && !form.proceeds.trim()) gaps.add('proceeds')
    if (step === 'cancel' && form.reason.trim().length < 3) gaps.add('reason')
    setMissing(gaps)
    if (gaps.size > 0) return
    try {
      if (step === 'approve' || step === 'reject')
        await change.mutateAsync({
          step,
          body: {
            board_minute_ref: form.minute.trim() || null,
            comment: form.comment.trim() || null,
          },
        })
      else if (step === 'complete')
        await change.mutateAsync({
          step,
          body: {
            disposal_date: form.date,
            actual_proceeds: form.proceeds.trim() || null,
            buyer_recipient: form.buyer.trim() || null,
          },
        })
      else await change.mutateAsync({ step, body: { reason: form.reason.trim() } })
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={titles[step]} onClose={onClose}>
      <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
        <p className="text-sm text-slate-700">
          {t(`disposals.explainStep.${step}`, { name: `${d.asset_tag} ${d.asset_name}` })}
        </p>
        {step === 'approve' && (
          <TextField
            label={t('members.boardMinuteRef')}
            maxLength={60}
            value={form.minute}
            error={need('minute')}
            onChange={set('minute')}
          />
        )}
        {(step === 'approve' || step === 'reject') && (
          <TextArea
            label={t('disposals.comment')}
            maxLength={500}
            value={form.comment}
            error={need('comment')}
            onChange={set('comment')}
          />
        )}
        {step === 'complete' && (
          <>
            <TextField
              label={t('disposals.date')}
              type="date"
              max={todayIso()}
              value={form.date}
              error={need('date')}
              onChange={set('date')}
            />
            <TextField
              label={t('disposals.actualProceeds')}
              inputMode="decimal"
              value={form.proceeds}
              error={need('proceeds')}
              onChange={set('proceeds')}
            />
            <TextField
              label={t('disposals.buyer')}
              maxLength={150}
              value={form.buyer}
              onChange={set('buyer')}
            />
          </>
        )}
        {step === 'cancel' && (
          <TextArea
            label={t('receipts.reason')}
            maxLength={500}
            value={form.reason}
            error={need('reason')}
            onChange={set('reason')}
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
