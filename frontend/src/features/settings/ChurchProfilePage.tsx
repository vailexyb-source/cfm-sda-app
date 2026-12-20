import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { api, unwrap, type Schemas } from '../../api/client'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDateTime } from '../../lib/format'
import {
  applyServerErrors,
  optional,
  optionalEmail,
  optionalPhone,
  required,
} from '../../lib/forms'

const schema = z.object({
  name: required(150),
  district_name: optional(150),
  conference_name: optional(150),
  union_name: optional(150),
  pastor_name: optional(150),
  address: optional(255),
  phone: optionalPhone,
  email: optionalEmail,
  fiscal_year_start_month: z.string(),
  member_no_prefix: z
    .string()
    .trim()
    .toUpperCase()
    .regex(/^[A-Z]{2,6}$/, 'validation.prefix'),
  expiry_alert_days: z
    .string()
    .regex(/^\d+$/, 'validation.number')
    .refine((v) => Number(v) >= 1 && Number(v) <= 365, 'validation.range'),
})
type Values = z.infer<typeof schema>
const FIELDS = Object.keys(schema.shape)

type Profile = Schemas['ChurchProfileOut']

export function ChurchProfilePage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const profile = useQuery({
    queryKey: ['church-profile'],
    queryFn: () => unwrap(api.GET('/api/v1/church-profile')),
  })
  return (
    <>
      <PageHeader title={t('settings.churchTitle')} />
      {profile.isError && <Alert tone="error">{errorMessage(profile.error)}</Alert>}
      {profile.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {profile.data && <ProfileForm profile={profile.data} />}
    </>
  )
}

function ProfileForm({ profile }: { profile: Profile }) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const client = useQueryClient()
  const [saved, setSaved] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const save = useMutation({
    mutationFn: (body: Schemas['ChurchProfileUpdate']) =>
      unwrap(api.PUT('/api/v1/church-profile', { body })),
    onSuccess: (data) => client.setQueryData(['church-profile'], data),
  })
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: profile.name,
      district_name: profile.district_name ?? '',
      conference_name: profile.conference_name ?? '',
      union_name: profile.union_name ?? '',
      pastor_name: profile.pastor_name ?? '',
      address: profile.address ?? '',
      phone: profile.phone ?? '',
      email: profile.email ?? '',
      fiscal_year_start_month: String(profile.fiscal_year_start_month),
      member_no_prefix: profile.member_no_prefix,
      expiry_alert_days: String(profile.expiry_alert_days),
    },
  })
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const months = Array.from({ length: 12 }, (_, i) => ({
    value: String(i + 1),
    label: new Date(2026, i, 1).toLocaleString(i18n.resolvedLanguage, { month: 'long' }),
  }))

  const onSubmit = async (v: Values) => {
    setSaved(false)
    setFailure(null)
    const text = (s: string) => s.trim() || null
    try {
      await save.mutateAsync({
        name: v.name.trim(),
        district_name: text(v.district_name),
        conference_name: text(v.conference_name),
        union_name: text(v.union_name),
        pastor_name: text(v.pastor_name),
        address: text(v.address),
        phone: text(v.phone),
        email: text(v.email),
        fiscal_year_start_month: Number(v.fiscal_year_start_month),
        member_no_prefix: v.member_no_prefix,
        expiry_alert_days: Number(v.expiry_alert_days),
      })
      setSaved(true)
    } catch (error) {
      if (!applyServerErrors(error, setError, FIELDS)) setFailure(error)
    }
  }

  return (
    <form noValidate onSubmit={handleSubmit(onSubmit)} className="max-w-3xl space-y-4">
      <div className="grid gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2">
        <TextField
          label={t('settings.church.name')}
          error={err('name')}
          className="sm:col-span-2"
          {...register('name')}
        />
        <TextField
          label={t('settings.church.district')}
          error={err('district_name')}
          {...register('district_name')}
        />
        <TextField
          label={t('settings.church.conference')}
          error={err('conference_name')}
          {...register('conference_name')}
        />
        <TextField
          label={t('settings.church.union')}
          error={err('union_name')}
          {...register('union_name')}
        />
        <TextField
          label={t('settings.church.pastor')}
          hint={t('settings.church.pastorHint')}
          error={err('pastor_name')}
          {...register('pastor_name')}
        />
        <TextField
          label={t('settings.church.address')}
          error={err('address')}
          {...register('address')}
        />
        <TextField
          type="tel"
          label={t('settings.church.phone')}
          error={err('phone')}
          {...register('phone')}
        />
        <TextField
          type="email"
          label={t('settings.church.email')}
          error={err('email')}
          {...register('email')}
        />
        <Select
          label={t('settings.church.fiscalYearStart')}
          options={months}
          {...register('fiscal_year_start_month')}
        />
        <TextField
          label={t('settings.church.prefix')}
          hint={t('settings.church.prefixHint')}
          error={err('member_no_prefix')}
          {...register('member_no_prefix')}
        />
        <TextField
          type="number"
          min={1}
          max={365}
          label={t('settings.church.expiryAlertDays')}
          error={err('expiry_alert_days')}
          {...register('expiry_alert_days')}
        />
        <div>
          <p className="text-sm font-medium text-slate-700">{t('settings.church.currency')}</p>
          <p className="mt-2 text-sm">{profile.currency_code}</p>
        </div>
      </div>
      {saved && <Alert tone="success">{t('common.saved')}</Alert>}
      {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
      <div className="flex items-center gap-4">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? t('common.wait') : t('common.save')}
        </Button>
        <span className="text-xs text-slate-500">
          {t('settings.lastUpdated', { date: formatDateTime(profile.updated_at) })}
        </span>
      </div>
    </form>
  )
}
