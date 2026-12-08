import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { api, unwrap } from '../../api/client'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { applyServerErrors, idOrNull, required } from '../../lib/forms'
import { FUND_TYPES, useEnumLabel, useEnumOptions } from '../members/labels'
import { useFundAccounts, useSaveFundAccount, type FundAccount, type FundType } from './api'

function useDepartments() {
  return useQuery({
    queryKey: ['departments', 'active'],
    queryFn: () => unwrap(api.GET('/api/v1/departments')),
  })
}

export function FundAccountsPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const funds = useFundAccounts(true)
  const departments = useDepartments()
  // undefined: closed; null: new fund; otherwise the one being edited.
  const [editing, setEditing] = useState<FundAccount | null | undefined>(undefined)
  const close = useCallback(() => setEditing(undefined), [])
  const english = i18n.resolvedLanguage === 'en'
  const departmentName = (id: number | null) => {
    const d = departments.data?.find((dep) => dep.id === id)
    return d ? (english ? d.name_en : d.name_sw) : ''
  }

  return (
    <>
      <PageHeader
        title={t('finance.funds.title')}
        subtitle={t('finance.funds.explain')}
        actions={<Button onClick={() => setEditing(null)}>{t('finance.funds.new')}</Button>}
      />
      {editing !== undefined && <FundDialog fund={editing} onClose={close} />}
      {funds.isError && <Alert tone="error">{errorMessage(funds.error)}</Alert>}
      {funds.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {funds.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('finance.code')}</th>
                <th className="px-3 py-2">{t('finance.name')}</th>
                <th className="px-3 py-2">{t('finance.fundType')}</th>
                <th className="px-3 py-2">{t('finance.funds.department')}</th>
                <th className="px-3 py-2">
                  <span className="sr-only">{t('common.edit')}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {funds.data.map((f) => (
                <tr
                  key={f.id}
                  className={`border-t border-slate-100 ${f.is_active ? '' : 'text-slate-400'}`}
                >
                  <td className="px-3 py-2 font-mono text-xs">{f.code}</td>
                  <td className="px-3 py-2">
                    {english ? f.name_en : f.name_sw}
                    {!f.is_active && <span className="ml-2 text-xs">({t('common.inactive')})</span>}
                  </td>
                  <td className="px-3 py-2">{label('fundType', f.fund_type)}</td>
                  <td className="px-3 py-2">{departmentName(f.department_id)}</td>
                  <td className="px-3 py-2 text-right">
                    <Button
                      variant="link"
                      aria-label={`${t('common.edit')} ${f.code}`}
                      onClick={() => setEditing(f)}
                    >
                      {t('common.edit')}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

const schema = z.object({
  code: z
    .string()
    .trim()
    .toUpperCase()
    .regex(/^[A-Z][A-Z0-9_]{1,29}$/, 'validation.code'),
  name_sw: required(100),
  name_en: required(100),
  fund_type: z.string().min(1, 'validation.required'),
  department_id: z.string(),
  display_order: z.string().regex(/^\d{1,4}$/, 'validation.number'),
  is_active: z.boolean(),
})
type Values = z.infer<typeof schema>

function FundDialog({ fund, onClose }: { fund: FundAccount | null; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const save = useSaveFundAccount(fund?.id)
  const departments = useDepartments()
  const typeOptions = useEnumOptions('fundType', FUND_TYPES)
  const [failure, setFailure] = useState<unknown>(null)
  const {
    register,
    handleSubmit,
    setError,
    control,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      code: fund?.code ?? '',
      name_sw: fund?.name_sw ?? '',
      name_en: fund?.name_en ?? '',
      fund_type: fund?.fund_type ?? '',
      department_id: fund?.department_id ? String(fund.department_id) : '',
      display_order: String(fund?.display_order ?? 0),
      is_active: fund?.is_active ?? true,
    },
  })
  // Only a local fund belongs to a department (BR-CFG-03).
  const local = useWatch({ control, name: 'fund_type' }) === 'LOCAL'
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }
  const english = i18n.resolvedLanguage === 'en'
  const departmentOptions = (departments.data ?? []).map((d) => ({
    value: String(d.id),
    label: english ? d.name_en : d.name_sw,
  }))

  const onSubmit = async (v: Values) => {
    setFailure(null)
    const common = {
      name_sw: v.name_sw.trim(),
      name_en: v.name_en.trim(),
      department_id: local ? idOrNull(v.department_id) : null,
      display_order: Number(v.display_order),
    }
    try {
      await save.mutateAsync(
        fund
          ? { ...common, is_active: v.is_active }
          : { ...common, code: v.code, fund_type: v.fund_type as FundType },
      )
      onClose()
    } catch (error) {
      if (!applyServerErrors(error, setError, Object.keys(schema.shape))) setFailure(error)
    }
  }

  // A <select> shows its saved value only if that option exists when it first renders.
  if (!departments.data) {
    return (
      <Dialog title={fund ? t('finance.funds.edit') : t('finance.funds.new')} onClose={onClose}>
        {departments.isError ? (
          <Alert tone="error">{errorMessage(departments.error)}</Alert>
        ) : (
          <p className="text-sm text-slate-600">{t('common.loading')}</p>
        )}
      </Dialog>
    )
  }

  return (
    <Dialog title={fund ? t('finance.funds.edit') : t('finance.funds.new')} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <TextField
          label={t('finance.code')}
          hint={t('finance.codeHint')}
          readOnly={fund !== null}
          error={err('code')}
          {...register('code')}
        />
        <TextField
          label={t('finance.nameSw')}
          lang="sw"
          error={err('name_sw')}
          {...register('name_sw')}
        />
        <TextField
          label={t('finance.nameEn')}
          lang="en"
          error={err('name_en')}
          {...register('name_en')}
        />
        <Select
          label={t('finance.fundType')}
          placeholder={t('common.choose')}
          options={typeOptions}
          disabled={fund !== null}
          error={err('fund_type')}
          {...register('fund_type')}
        />
        {local && (
          <Select
            label={t('finance.funds.department')}
            placeholder={t('common.none')}
            options={departmentOptions}
            {...register('department_id')}
          />
        )}
        <TextField
          type="number"
          min={0}
          max={9999}
          label={t('settings.dept.order')}
          error={err('display_order')}
          {...register('display_order')}
        />
        {fund && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...register('is_active')} />
            {t('finance.inUse')}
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
