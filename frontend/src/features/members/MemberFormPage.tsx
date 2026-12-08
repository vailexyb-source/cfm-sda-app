import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { z } from 'zod'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, todayIso } from '../../lib/format'
import {
  applyServerErrors,
  idOrNull,
  optional,
  optionalEmail,
  optionalPhone,
  pastDate,
  required,
} from '../../lib/forms'
import {
  findDuplicates,
  useChurches,
  useCreateMember,
  useHouseholdChoices,
  useMember,
  useUpdateMember,
  type Duplicate,
  type Member,
  type MemberUpdate,
} from './api'
import {
  GENDERS,
  HOUSEHOLD_ROLES,
  JOIN_METHODS,
  MARITAL_STATUSES,
  useEnumLabel,
  useEnumOptions,
} from './labels'

const schema = z
  .object({
    first_name: required(60),
    middle_name: optional(60),
    last_name: required(60),
    gender: z.string().min(1, 'validation.required'),
    date_of_birth: pastDate,
    marital_status: z.string(),
    phone: optionalPhone,
    alt_phone: optionalPhone,
    email: optionalEmail,
    residence: optional(255),
    occupation: optional(100),
    household_id: z.string(),
    household_role: z.string(),
    membership_status: z.string(),
    join_method: z.string(),
    join_date: pastDate,
    baptism_date: pastDate,
    baptism_place: optional(150),
    baptized_by: optional(150),
    previous_church_id: z.string(),
    notes: optional(2000),
  })
  .superRefine((v, ctx) => {
    if (v.household_role && !v.household_id) {
      ctx.addIssue({ code: 'custom', path: ['household_id'], message: 'validation.householdFirst' })
    }
    for (const field of ['join_date', 'baptism_date'] as const) {
      if (v[field] && v.date_of_birth && v[field] < v.date_of_birth) {
        ctx.addIssue({ code: 'custom', path: [field], message: 'validation.beforeBirth' })
      }
    }
    if (v.date_of_birth && v.date_of_birth < '1900-01-01') {
      ctx.addIssue({ code: 'custom', path: ['date_of_birth'], message: 'validation.tooEarly' })
    }
  })

type Values = z.infer<typeof schema>
const FIELDS = Object.keys(schema.shape) as (keyof Values)[]

function toValues(m?: Member): Values {
  return {
    first_name: m?.first_name ?? '',
    middle_name: m?.middle_name ?? '',
    last_name: m?.last_name ?? '',
    gender: m?.gender ?? '',
    date_of_birth: m?.date_of_birth ?? '',
    marital_status: m?.marital_status ?? '',
    phone: m?.phone ?? '',
    alt_phone: m?.alt_phone ?? '',
    email: m?.email ?? '',
    residence: m?.residence ?? '',
    occupation: m?.occupation ?? '',
    household_id: m?.household ? String(m.household.id) : '',
    household_role: m?.household_role ?? '',
    membership_status: m?.membership_status ?? 'ACTIVE',
    join_method: m?.join_method ?? '',
    join_date: m?.join_date ?? '',
    baptism_date: m?.baptism_date ?? '',
    baptism_place: m?.baptism_place ?? '',
    baptized_by: m?.baptized_by ?? '',
    previous_church_id: m?.previous_church ? String(m.previous_church.id) : '',
    notes: m?.notes ?? '',
  }
}

const text = (v: string) => (v.trim() === '' ? null : v.trim())
const choice = <T extends string>(v: string) => (v === '' ? null : (v as T))

/** Form values → the API body. Every field is sent, so clearing an input clears the value. */
function toBody(v: Values): MemberUpdate {
  return {
    first_name: v.first_name.trim(),
    middle_name: text(v.middle_name),
    last_name: v.last_name.trim(),
    gender: v.gender as 'M' | 'F',
    date_of_birth: text(v.date_of_birth),
    marital_status: choice(v.marital_status),
    phone: text(v.phone),
    alt_phone: text(v.alt_phone),
    email: text(v.email),
    residence: text(v.residence),
    occupation: text(v.occupation),
    household_id: idOrNull(v.household_id),
    household_role: choice(v.household_role),
    join_method: choice(v.join_method),
    join_date: text(v.join_date),
    baptism_date: text(v.baptism_date),
    baptism_place: text(v.baptism_place),
    baptized_by: text(v.baptized_by),
    previous_church_id: idOrNull(v.previous_church_id),
    notes: text(v.notes),
  }
}

export function MemberFormPage() {
  const { id } = useParams()
  const memberId = id ? Number(id) : undefined
  if (memberId === undefined) return <MemberForm />
  return <EditMember id={memberId} />
}

function EditMember({ id }: { id: number }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const member = useMember(id)
  if (member.isError) return <Alert tone="error">{errorMessage(member.error)}</Alert>
  if (!member.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <MemberForm member={member.data} />
}

function MemberForm({ member }: { member?: Member }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const households = useHouseholdChoices()
  const churches = useChurches()
  const create = useCreateMember()
  const update = useUpdateMember(member?.id ?? 0)
  const [duplicates, setDuplicates] = useState<Duplicate[] | null>(null)
  const [failure, setFailure] = useState<unknown>(null)
  const genderOptions = useEnumOptions('gender', GENDERS)
  const maritalOptions = useEnumOptions('marital', MARITAL_STATUSES)
  const roleOptions = useEnumOptions('householdRole', HOUSEHOLD_ROLES)
  const joinOptions = useEnumOptions('joinMethod', JOIN_METHODS)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: toValues(member) })

  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const onSubmit = async (values: Values) => {
    setFailure(null)
    const body = toBody(values)
    try {
      if (member) {
        await update.mutateAsync(body)
        void navigate(`/members/${member.id}`)
        return
      }
      // BR-MEM-07: warn about possible duplicates once; the second submit saves anyway.
      if (duplicates === null) {
        const found = await findDuplicates({
          first_name: values.first_name.trim(),
          last_name: values.last_name.trim(),
          date_of_birth: body.date_of_birth,
          phone: body.phone,
        })
        if (found.length > 0) {
          setDuplicates(found)
          return
        }
      }
      const created = await create.mutateAsync({
        ...body,
        first_name: values.first_name.trim(),
        last_name: values.last_name.trim(),
        gender: values.gender as 'M' | 'F',
        membership_status: values.membership_status as 'ACTIVE' | 'NON_MEMBER',
      })
      void navigate(`/members/${created.id}`)
    } catch (error) {
      if (!applyServerErrors(error, setError, FIELDS)) setFailure(error)
    }
  }

  const today = todayIso()
  const householdOptions = (households.data?.items ?? []).map((h) => ({
    value: String(h.id),
    label: h.name,
  }))
  if (
    member?.household &&
    !householdOptions.some((o) => o.value === String(member.household!.id))
  ) {
    householdOptions.unshift({ value: String(member.household.id), label: member.household.name })
  }
  const churchOptions = (churches.data ?? []).map((c) => ({ value: String(c.id), label: c.name }))

  // A <select> shows its saved value only if that option exists when it first renders.
  const listsFailed = households.error ?? churches.error
  if (listsFailed) return <Alert tone="error">{errorMessage(listsFailed)}</Alert>
  if (!households.data || !churches.data) {
    return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  }

  return (
    <>
      <PageHeader
        title={member ? t('members.editTitle', { name: member.full_name }) : t('members.register')}
        subtitle={member?.member_no}
      />
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="max-w-4xl space-y-6">
        <fieldset className="grid gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-3">
          <legend className="px-1 text-sm font-semibold">{t('member.sections.personal')}</legend>
          <TextField
            label={t('member.fields.first_name')}
            required
            error={err('first_name')}
            {...register('first_name')}
          />
          <TextField
            label={t('member.fields.middle_name')}
            error={err('middle_name')}
            {...register('middle_name')}
          />
          <TextField
            label={t('member.fields.last_name')}
            required
            error={err('last_name')}
            {...register('last_name')}
          />
          <Select
            label={t('member.fields.gender')}
            placeholder={t('common.choose')}
            options={genderOptions}
            error={err('gender')}
            required
            {...register('gender')}
          />
          <TextField
            type="date"
            max={today}
            label={t('member.fields.date_of_birth')}
            error={err('date_of_birth')}
            {...register('date_of_birth')}
          />
          <Select
            label={t('member.fields.marital_status')}
            placeholder={t('common.notRecorded')}
            options={maritalOptions}
            {...register('marital_status')}
          />
        </fieldset>

        <fieldset className="grid gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-3">
          <legend className="px-1 text-sm font-semibold">{t('member.sections.contact')}</legend>
          <TextField
            type="tel"
            label={t('member.fields.phone')}
            hint={t('member.phoneHint')}
            error={err('phone')}
            {...register('phone')}
          />
          <TextField
            type="tel"
            label={t('member.fields.alt_phone')}
            error={err('alt_phone')}
            {...register('alt_phone')}
          />
          <TextField
            type="email"
            label={t('member.fields.email')}
            error={err('email')}
            {...register('email')}
          />
          <TextField
            label={t('member.fields.residence')}
            error={err('residence')}
            {...register('residence')}
          />
          <TextField
            label={t('member.fields.occupation')}
            error={err('occupation')}
            {...register('occupation')}
          />
        </fieldset>

        <fieldset className="grid gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-3">
          <legend className="px-1 text-sm font-semibold">{t('member.sections.household')}</legend>
          <Select
            label={t('member.fields.household_id')}
            placeholder={t('common.none')}
            options={householdOptions}
            error={err('household_id')}
            {...register('household_id')}
          />
          <Select
            label={t('member.fields.household_role')}
            placeholder={t('common.notRecorded')}
            options={roleOptions}
            {...register('household_role')}
          />
        </fieldset>

        <fieldset className="grid gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-3">
          <legend className="px-1 text-sm font-semibold">{t('member.sections.membership')}</legend>
          {member ? (
            <div>
              <p className="text-sm font-medium text-slate-700">
                {t('member.fields.membership_status')}
              </p>
              <p className="mt-2 text-sm">{label('status', member.membership_status)}</p>
              <p className="text-xs text-slate-500">{t('members.statusOnProfile')}</p>
            </div>
          ) : (
            <Select
              label={t('member.fields.membership_status')}
              options={[
                { value: 'ACTIVE', label: label('status', 'ACTIVE') },
                { value: 'NON_MEMBER', label: label('status', 'NON_MEMBER') },
              ]}
              {...register('membership_status')}
            />
          )}
          <Select
            label={t('member.fields.join_method')}
            placeholder={t('common.notRecorded')}
            options={joinOptions}
            {...register('join_method')}
          />
          <TextField
            type="date"
            max={today}
            label={t('member.fields.join_date')}
            error={err('join_date')}
            {...register('join_date')}
          />
          <Select
            label={t('member.fields.previous_church_id')}
            placeholder={t('common.none')}
            options={churchOptions}
            {...register('previous_church_id')}
          />
          <TextField
            type="date"
            max={today}
            label={t('member.fields.baptism_date')}
            error={err('baptism_date')}
            {...register('baptism_date')}
          />
          <TextField
            label={t('member.fields.baptism_place')}
            error={err('baptism_place')}
            {...register('baptism_place')}
          />
          <TextField
            label={t('member.fields.baptized_by')}
            error={err('baptized_by')}
            {...register('baptized_by')}
          />
        </fieldset>

        <TextArea label={t('member.fields.notes')} error={err('notes')} {...register('notes')} />

        {duplicates && (
          <Alert tone="warning">
            <p className="font-medium">{t('members.duplicatesFound')}</p>
            <ul className="mt-2 list-disc pl-5">
              {duplicates.map((d) => (
                <li key={d.member.id}>
                  <Link to={`/members/${d.member.id}`} target="_blank" className="underline">
                    {d.member.full_name}
                  </Link>{' '}
                  ({d.member.member_no}) · {t(`members.duplicateReason.${d.reason}`)}
                </li>
              ))}
            </ul>
            <p className="mt-2">{t('members.duplicatesConfirm')}</p>
          </Alert>
        )}
        {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}

        <div className="flex gap-2">
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting
              ? t('common.wait')
              : duplicates
                ? t('members.saveAnyway')
                : t('common.save')}
          </Button>
          <Link
            to={member ? `/members/${member.id}` : '/members'}
            className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            {t('common.cancel')}
          </Link>
        </div>
        {member && (
          <p className="text-xs text-slate-500">
            {t('members.lastUpdated', { date: formatDate(member.updated_at) })}
          </p>
        )}
      </form>
    </>
  )
}
