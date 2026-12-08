import { zodResolver } from '@hookform/resolvers/zod'
import { useCallback, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { z } from 'zod'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { applyServerErrors, required } from '../../lib/forms'
import { FUND_TYPES, useEnumLabel, useEnumOptions } from '../members/labels'
import { useCategories, useSaveCategory, type FundType, type IncomeCategory } from './api'
import { SplitSummary } from './SplitSummary'

export function CategoriesPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const categories = useCategories(true)
  const [editing, setEditing] = useState<IncomeCategory | null | undefined>(undefined)
  const close = useCallback(() => setEditing(undefined), [])
  const english = i18n.resolvedLanguage === 'en'

  return (
    <>
      <PageHeader
        title={t('finance.categories.title')}
        subtitle={t('finance.categories.explain')}
        actions={<Button onClick={() => setEditing(null)}>{t('finance.categories.new')}</Button>}
      />
      {editing !== undefined && <CategoryDialog category={editing} onClose={close} />}
      {categories.isError && <Alert tone="error">{errorMessage(categories.error)}</Alert>}
      {categories.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {categories.data &&
        FUND_TYPES.map((group) => (
          <section key={group} className="mb-6">
            <h2 className="mb-2 font-semibold">{label('fundType', group)}</h2>
            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-100 text-left text-slate-700">
                  <tr>
                    <th className="w-48 px-3 py-2">{t('finance.code')}</th>
                    <th className="px-3 py-2">{t('finance.name')}</th>
                    <th className="px-3 py-2">{t('finance.categories.currentSplit')}</th>
                    <th className="px-3 py-2">
                      <span className="sr-only">{t('common.edit')}</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {categories.data
                    .filter((c) => c.grid_group === group)
                    .map((c) => (
                      <tr
                        key={c.id}
                        className={`border-t border-slate-100 ${c.is_active ? '' : 'text-slate-400'}`}
                      >
                        <td className="px-3 py-2 font-mono text-xs">{c.code}</td>
                        <td className="px-3 py-2">
                          <Link
                            to={`/finance/categories/${c.id}`}
                            className="text-brand-700 hover:underline"
                          >
                            {english ? c.name_en : c.name_sw}
                          </Link>
                          {!c.is_active && (
                            <span className="ml-2 text-xs">({t('common.inactive')})</span>
                          )}
                        </td>
                        <td className="px-3 py-2">
                          <SplitSummary rules={c.current_rules} />
                          {c.pending_proposal_id !== null && (
                            <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-900">
                              {t('finance.proposals.awaiting')}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-right">
                          <Button
                            variant="link"
                            aria-label={`${t('common.edit')} ${c.code}`}
                            onClick={() => setEditing(c)}
                          >
                            {t('common.edit')}
                          </Button>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </section>
        ))}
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
  grid_group: z.string().min(1, 'validation.required'),
  display_order: z.string().regex(/^\d{1,4}$/, 'validation.number'),
  is_active: z.boolean(),
})
type Values = z.infer<typeof schema>

function CategoryDialog({
  category,
  onClose,
}: {
  category: IncomeCategory | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const save = useSaveCategory(category?.id)
  const groupOptions = useEnumOptions('fundType', FUND_TYPES)
  const [failure, setFailure] = useState<unknown>(null)
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      code: category?.code ?? '',
      name_sw: category?.name_sw ?? '',
      name_en: category?.name_en ?? '',
      grid_group: category?.grid_group ?? '',
      display_order: String(category?.display_order ?? 0),
      is_active: category?.is_active ?? true,
    },
  })
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const onSubmit = async (v: Values) => {
    setFailure(null)
    const common = {
      name_sw: v.name_sw.trim(),
      name_en: v.name_en.trim(),
      display_order: Number(v.display_order),
    }
    try {
      await save.mutateAsync(
        category
          ? { ...common, is_active: v.is_active }
          : { ...common, code: v.code, grid_group: v.grid_group as FundType },
      )
      onClose()
    } catch (error) {
      if (!applyServerErrors(error, setError, Object.keys(schema.shape))) setFailure(error)
    }
  }

  return (
    <Dialog
      title={category ? t('finance.categories.edit') : t('finance.categories.new')}
      onClose={onClose}
    >
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <TextField
          label={t('finance.code')}
          hint={t('finance.codeHint')}
          readOnly={category !== null}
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
          label={t('finance.categories.grid')}
          placeholder={t('common.choose')}
          options={groupOptions}
          disabled={category !== null}
          error={err('grid_group')}
          {...register('grid_group')}
        />
        <TextField
          type="number"
          min={0}
          max={9999}
          label={t('settings.dept.order')}
          error={err('display_order')}
          {...register('display_order')}
        />
        {category ? (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...register('is_active')} />
            {t('finance.inUse')}
          </label>
        ) : (
          <p className="text-xs text-slate-600">{t('finance.categories.splitAfter')}</p>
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
