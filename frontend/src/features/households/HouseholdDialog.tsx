import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { applyServerErrors, optional, optionalPhone, required } from '../../lib/forms'
import { useSaveHousehold, type Household } from '../members/api'

const schema = z.object({
  name: required(150),
  address: optional(255),
  phone: optionalPhone,
  is_active: z.boolean(),
})
type Values = z.infer<typeof schema>

/** Create a household, or edit one when `household` is given. */
export function HouseholdDialog({
  household,
  onClose,
  onSaved,
}: {
  household?: Household
  onClose: () => void
  onSaved?: (household: Household) => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const save = useSaveHousehold(household?.id)
  const [failure, setFailure] = useState<unknown>(null)
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: household?.name ?? '',
      address: household?.address ?? '',
      phone: household?.phone ?? '',
      is_active: household?.is_active ?? true,
    },
  })
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const onSubmit = async (v: Values) => {
    setFailure(null)
    try {
      const saved = await save.mutateAsync({
        name: v.name.trim(),
        address: v.address.trim() || null,
        phone: v.phone.trim() || null,
        ...(household ? { is_active: v.is_active } : {}),
      })
      onSaved?.(saved)
      onClose()
    } catch (error) {
      if (!applyServerErrors(error, setError, ['name', 'address', 'phone'])) setFailure(error)
    }
  }

  return (
    <Dialog title={household ? t('households.edit') : t('households.new')} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <TextField
          label={t('households.name')}
          hint={t('households.nameHint')}
          error={err('name')}
          {...register('name')}
        />
        <TextField
          label={t('households.address')}
          error={err('address')}
          {...register('address')}
        />
        <TextField
          type="tel"
          label={t('households.phone')}
          error={err('phone')}
          {...register('phone')}
        />
        {household && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...register('is_active')} />
            {t('households.active')}
          </label>
        )}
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
