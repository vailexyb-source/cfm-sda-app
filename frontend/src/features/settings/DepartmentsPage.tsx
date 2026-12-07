import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { api, unwrap, type Schemas } from '../../api/client'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { applyServerErrors, optional, required } from '../../lib/forms'

type Department = Schemas['DepartmentOut']

export function DepartmentsPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const departments = useQuery({
    queryKey: ['departments', 'all'],
    queryFn: () =>
      unwrap(api.GET('/api/v1/departments', { params: { query: { include_inactive: true } } })),
  })
  // undefined: closed; null: new department; otherwise the one being edited.
  const [editing, setEditing] = useState<Department | null | undefined>(undefined)
  const closeDialog = useCallback(() => setEditing(undefined), [])
  const english = i18n.resolvedLanguage === 'en'

  return (
    <>
      <PageHeader
        title={t('settings.departmentsTitle')}
        actions={<Button onClick={() => setEditing(null)}>{t('settings.dept.new')}</Button>}
      />
      {editing !== undefined && <DepartmentDialog department={editing} onClose={closeDialog} />}
      {departments.isError && <Alert tone="error">{errorMessage(departments.error)}</Alert>}
      {departments.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {departments.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('settings.dept.order')}</th>
                <th className="px-3 py-2">{t('settings.dept.code')}</th>
                <th className="px-3 py-2">{t('settings.dept.name')}</th>
                <th className="px-3 py-2">{t('settings.dept.description')}</th>
                <th className="px-3 py-2">
                  <span className="sr-only">{t('common.edit')}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {departments.data.map((d) => (
                <tr
                  key={d.id}
                  className={`border-t border-slate-100 ${d.is_active ? '' : 'text-slate-400'}`}
                >
                  <td className="px-3 py-2">{d.display_order}</td>
                  <td className="px-3 py-2 font-mono text-xs">{d.code}</td>
                  <td className="px-3 py-2">
                    {english ? d.name_en : d.name_sw}
                    {!d.is_active && <span className="ml-2 text-xs">({t('common.inactive')})</span>}
                  </td>
                  <td className="px-3 py-2">{d.description ?? ''}</td>
                  <td className="px-3 py-2 text-right">
                    <Button
                      variant="link"
                      aria-label={`${t('common.edit')} ${d.code}`}
                      onClick={() => setEditing(d)}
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
  description: optional(500),
  display_order: z.string().regex(/^\d{1,4}$/, 'validation.number'),
  is_active: z.boolean(),
})
type Values = z.infer<typeof schema>

function DepartmentDialog({
  department,
  onClose,
}: {
  department: Department | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const client = useQueryClient()
  const [failure, setFailure] = useState<unknown>(null)
  const save = useMutation({
    mutationFn: (v: Values) => {
      const fields = {
        name_sw: v.name_sw.trim(),
        name_en: v.name_en.trim(),
        description: v.description.trim() || null,
        display_order: Number(v.display_order),
      }
      return department
        ? unwrap(
            api.PATCH('/api/v1/departments/{department_id}', {
              params: { path: { department_id: department.id } },
              body: { ...fields, is_active: v.is_active },
            }),
          )
        : unwrap(api.POST('/api/v1/departments', { body: { ...fields, code: v.code } }))
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ['departments'] }),
  })
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      code: department?.code ?? '',
      name_sw: department?.name_sw ?? '',
      name_en: department?.name_en ?? '',
      description: department?.description ?? '',
      display_order: String(department?.display_order ?? 0),
      is_active: department?.is_active ?? true,
    },
  })
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const onSubmit = async (v: Values) => {
    setFailure(null)
    try {
      await save.mutateAsync(v)
      onClose()
    } catch (error) {
      if (!applyServerErrors(error, setError, Object.keys(schema.shape))) setFailure(error)
    }
  }

  return (
    <Dialog title={department ? t('settings.dept.edit') : t('settings.dept.new')} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <TextField
          label={t('settings.dept.code')}
          hint={t('settings.dept.codeHint')}
          readOnly={department !== null}
          error={err('code')}
          {...register('code')}
        />
        <TextField
          label={t('settings.dept.nameSw')}
          lang="sw"
          error={err('name_sw')}
          {...register('name_sw')}
        />
        <TextField
          label={t('settings.dept.nameEn')}
          lang="en"
          error={err('name_en')}
          {...register('name_en')}
        />
        <TextArea
          label={t('settings.dept.description')}
          error={err('description')}
          {...register('description')}
        />
        <TextField
          type="number"
          min={0}
          max={9999}
          label={t('settings.dept.order')}
          error={err('display_order')}
          {...register('display_order')}
        />
        {department && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...register('is_active')} />
            {t('settings.dept.active')}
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
