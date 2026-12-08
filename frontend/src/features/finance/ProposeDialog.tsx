import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useFieldArray, useForm, useWatch } from 'react-hook-form'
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
import { required } from '../../lib/forms'
import { useEnumLabel } from '../members/labels'
import { percent, useFundAccounts, usePropose, type IncomeCategory } from './api'

/** "58.5" → 5850 hundredths; NaN for anything that is not a 0–2 decimal number. */
function cents(value: string): number {
  return /^\d{1,3}(\.\d{1,2})?$/.test(value.trim()) ? Math.round(Number(value) * 100) : NaN
}

const schema = z
  .object({
    effective_from: z.string().min(1, 'validation.required'),
    reason: required(500),
    lines: z
      .array(
        z.object({
          fund_account_id: z.string().min(1, 'validation.required'),
          percentage: z.string().refine((v) => {
            const c = cents(v)
            return c > 0 && c <= 10000
          }, 'validation.percentage'),
        }),
      )
      .min(1),
    remainder: z.string(),
  })
  .superRefine((v, ctx) => {
    const total = v.lines.reduce((sum, line) => sum + (cents(line.percentage) || 0), 0)
    if (total !== 10000) {
      ctx.addIssue({ code: 'custom', path: ['lines'], message: 'validation.total100' })
    }
    const funds = v.lines.map((line) => line.fund_account_id).filter(Boolean)
    if (new Set(funds).size !== funds.length) {
      ctx.addIssue({ code: 'custom', path: ['lines'], message: 'validation.fundTwice' })
    }
    if (v.remainder === '' || Number(v.remainder) >= v.lines.length) {
      ctx.addIssue({ code: 'custom', path: ['remainder'], message: 'validation.remainder' })
    }
  })
type Values = z.infer<typeof schema>

/** BR-CFG-02/04: a new split for a category from a date, sent to the pastor for approval. */
export function ProposeDialog({
  category,
  onClose,
}: {
  category: IncomeCategory
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const funds = useFundAccounts()
  const propose = usePropose(category.id)
  const [failure, setFailure] = useState<unknown>(null)
  const current = category.current_rules
  const {
    register,
    handleSubmit,
    control,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      effective_from: todayIso(),
      reason: '',
      // Start from the current split: most changes adjust it.
      lines: current.length
        ? current.map((r) => ({
            fund_account_id: String(r.fund_account_id),
            percentage: String(Number(r.percentage)),
          }))
        : [{ fund_account_id: '', percentage: '100' }],
      remainder: current.length ? String(current.findIndex((r) => r.receives_remainder)) : '0',
    },
  })
  const { fields, append, remove } = useFieldArray({ control, name: 'lines' })
  const lines = useWatch({ control, name: 'lines' })
  const total = lines.reduce((sum, line) => sum + (cents(line.percentage) || 0), 0) / 100

  const english = i18n.resolvedLanguage === 'en'
  const fundOptions = (funds.data ?? []).map((f) => ({
    value: String(f.id),
    label: `${english ? f.name_en : f.name_sw} (${label('fundType', f.fund_type)})`,
  }))
  const err = (message?: string) => (message ? t(message) : undefined)

  const onSubmit = async (v: Values) => {
    setFailure(null)
    try {
      await propose.mutateAsync({
        effective_from: v.effective_from,
        reason: v.reason.trim(),
        lines: v.lines.map((line, index) => ({
          fund_account_id: Number(line.fund_account_id),
          percentage: (cents(line.percentage) / 100).toFixed(2),
          receives_remainder: index === Number(v.remainder),
        })),
      })
      onClose()
    } catch (error) {
      setFailure(error)
    }
  }

  // A <select> shows its saved value only if that option exists when it first renders.
  if (!funds.data) {
    return (
      <Dialog title={t('finance.proposals.new')} onClose={onClose}>
        {funds.isError ? (
          <Alert tone="error">{errorMessage(funds.error)}</Alert>
        ) : (
          <p className="text-sm text-slate-600">{t('common.loading')}</p>
        )}
      </Dialog>
    )
  }

  return (
    <Dialog title={t('finance.proposals.new')} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <p className="text-sm text-slate-700">
          {english ? category.name_en : category.name_sw}
          {current.length > 0 && (
            <span className="text-slate-500">
              {' · '}
              {t('finance.categories.currentSplit')}:{' '}
              {current.map((r) => percent(r.percentage)).join(' / ')}
            </span>
          )}
        </p>
        <fieldset>
          <legend className="mb-2 text-sm font-medium text-slate-700">
            {t('finance.proposals.lines')}
          </legend>
          <div className="space-y-2">
            {fields.map((field, index) => (
              <div key={field.id} className="flex items-end gap-2">
                <Select
                  label={t('finance.proposals.fund', { n: index + 1 })}
                  placeholder={t('common.choose')}
                  options={fundOptions}
                  error={err(errors.lines?.[index]?.fund_account_id?.message)}
                  className="flex-1"
                  {...register(`lines.${index}.fund_account_id`)}
                />
                <TextField
                  label={t('finance.proposals.percent', { n: index + 1 })}
                  inputMode="decimal"
                  error={err(errors.lines?.[index]?.percentage?.message)}
                  className="w-24"
                  {...register(`lines.${index}.percentage`)}
                />
                <label className="mb-2 flex items-center gap-1 text-xs">
                  <input type="radio" value={String(index)} {...register('remainder')} />
                  {t('finance.remainder')}
                </label>
                <Button
                  variant="link"
                  className="mb-2"
                  disabled={fields.length === 1}
                  aria-label={t('finance.proposals.removeLine', { n: index + 1 })}
                  onClick={() => remove(index)}
                >
                  ✕
                </Button>
              </div>
            ))}
          </div>
          <div className="mt-2 flex items-center justify-between text-sm">
            <Button variant="link" onClick={() => append({ fund_account_id: '', percentage: '' })}>
              {t('finance.proposals.addLine')}
            </Button>
            <span className={total === 100 ? 'text-green-800' : 'text-red-700'}>
              {t('finance.proposals.total', { total })}
            </span>
          </div>
          {errors.lines?.root?.message && (
            <p className="mt-1 text-xs text-red-700">{t(errors.lines.root.message)}</p>
          )}
          {errors.lines?.message && (
            <p className="mt-1 text-xs text-red-700">{t(errors.lines.message)}</p>
          )}
          {errors.remainder?.message && (
            <p className="mt-1 text-xs text-red-700">{t(errors.remainder.message)}</p>
          )}
          <p className="mt-1 text-xs text-slate-500">{t('finance.remainderHint')}</p>
        </fieldset>
        <TextField
          type="date"
          label={t('finance.proposals.effectiveFrom')}
          hint={t('finance.proposals.effectiveHint')}
          error={err(errors.effective_from?.message)}
          {...register('effective_from')}
        />
        <TextArea
          label={t('finance.proposals.reason')}
          error={err(errors.reason?.message)}
          {...register('reason')}
        />
        {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? t('common.wait') : t('finance.proposals.send')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
