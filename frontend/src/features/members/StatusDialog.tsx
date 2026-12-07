import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { todayIso } from '../../lib/format'
import { optional, required } from '../../lib/forms'
import { useChangeStatus, type Member, type MembershipStatus } from './api'
import { STATUSES, useEnumOptions } from './labels'

const schema = z.object({
  status: z.string().min(1, 'validation.required'),
  effective_date: z
    .string()
    .min(1, 'validation.required')
    .refine((v) => v <= todayIso(), 'validation.future'),
  reason: required(500),
  board_minute_ref: optional(60),
})
type Values = z.infer<typeof schema>

/** BR-MEM-05: every status change is recorded with a date and a reason. */
export function StatusDialog({ member, onClose }: { member: Member; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const change = useChangeStatus(member.id)
  const [failure, setFailure] = useState<unknown>(null)
  const options = useEnumOptions('status', STATUSES).filter(
    (o) => o.value !== member.membership_status,
  )
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { status: '', effective_date: todayIso(), reason: '', board_minute_ref: '' },
  })
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const onSubmit = async (v: Values) => {
    setFailure(null)
    try {
      await change.mutateAsync({
        status: v.status as MembershipStatus,
        effective_date: v.effective_date,
        reason: v.reason.trim(),
        board_minute_ref: v.board_minute_ref.trim() || null,
      })
      onClose()
    } catch (error) {
      setFailure(error)
    }
  }

  return (
    <Dialog title={t('members.changeStatus')} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <Select
          label={t('members.newStatus')}
          placeholder={t('common.choose')}
          options={options}
          error={err('status')}
          {...register('status')}
        />
        <TextField
          type="date"
          max={todayIso()}
          label={t('members.effectiveDate')}
          error={err('effective_date')}
          {...register('effective_date')}
        />
        <TextArea label={t('members.reason')} error={err('reason')} {...register('reason')} />
        <TextField
          label={t('members.boardMinuteRef')}
          hint={t('members.boardMinuteHint')}
          error={err('board_minute_ref')}
          {...register('board_minute_ref')}
        />
        {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? t('common.wait') : t('common.save')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
