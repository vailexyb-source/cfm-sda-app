import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import {
  useActiveDepartments,
  useCreatePosition,
  usePositions,
  useUpdatePosition,
  type Position,
} from './api'

/** Nafasi za uongozi: church offices and each department's positions (leadership.manage). */
export function PositionsPage() {
  const { t, i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  const errorMessage = useErrorMessage()
  const positions = usePositions(true)
  const update = useUpdatePosition()
  const [adding, setAdding] = useState(false)

  const place = (p: Position) =>
    (english ? p.department_name_en : p.department_name_sw) ?? t('leadership.churchOffice')

  return (
    <>
      <PageHeader
        title={t('leadership.positions')}
        subtitle={t('leadership.positionsExplain')}
        actions={<Button onClick={() => setAdding(true)}>{t('leadership.newPosition')}</Button>}
      />
      {adding && <NewPositionDialog onClose={() => setAdding(false)} />}
      {positions.isError && <Alert tone="error">{errorMessage(positions.error)}</Alert>}
      {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
      {positions.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('leadership.place')}</th>
                <th className="px-3 py-2">{t('leadership.position')}</th>
                <th className="px-3 py-2">{t('settings.dept.code')}</th>
                <th className="px-3 py-2 text-right">{t('leadership.maxHolders')}</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {positions.data.map((p) => (
                <tr
                  key={p.id}
                  className={`border-t border-slate-100 ${p.is_active ? '' : 'text-slate-500'}`}
                >
                  <td className="px-3 py-2">{place(p)}</td>
                  <td className="px-3 py-2">
                    {english ? p.title_en : p.title_sw}
                    {p.is_head && (
                      <span className="ml-2 rounded bg-sky-100 px-1.5 text-xs text-sky-800">
                        {t('leadership.head')}
                      </span>
                    )}
                    {!p.is_active && ` (${t('common.inactive')})`}
                  </td>
                  <td className="px-3 py-2 font-mono text-xs">{p.code}</td>
                  <td className="px-3 py-2 text-right">{p.max_holders ?? '—'}</td>
                  <td className="px-3 py-2 text-right">
                    <Button
                      variant="link"
                      className="text-xs"
                      disabled={update.isPending}
                      onClick={() => update.mutate({ id: p.id, body: { is_active: !p.is_active } })}
                    >
                      {p.is_active ? t('leadership.retire') : t('leadership.reuse')}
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

function NewPositionDialog({ onClose }: { onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  const errorMessage = useErrorMessage()
  const departments = useActiveDepartments()
  const create = useCreatePosition()
  const [form, setForm] = useState({ department: '', code: '', sw: '', en: '', max: '' })
  const [problem, setProblem] = useState<string | null>(null)
  const set = (field: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [field]: e.target.value })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const code = form.code.trim().toUpperCase()
    if (!/^[A-Z][A-Z0-9_]{1,39}$/.test(code)) return setProblem(t('leadership.codeInvalid'))
    if (!form.sw.trim() || !form.en.trim()) return setProblem(t('validation.required'))
    const max = form.max.trim() === '' ? null : Number(form.max)
    if (max !== null && (!Number.isInteger(max) || max < 1))
      return setProblem(t('leadership.maxInvalid'))
    setProblem(null)
    try {
      await create.mutateAsync({
        department_id: form.department ? Number(form.department) : null,
        code,
        title_sw: form.sw.trim(),
        title_en: form.en.trim(),
        is_head: false,
        max_holders: max,
        display_order: 50,
      })
      onClose()
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('leadership.newPosition')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <Select
          label={t('leadership.place')}
          value={form.department}
          onChange={set('department')}
          options={[
            { value: '', label: t('leadership.churchOffice') },
            ...(departments.data ?? []).map((d) => ({
              value: String(d.id),
              label: english ? d.name_en : d.name_sw,
            })),
          ]}
        />
        <TextField label={t('settings.dept.code')} value={form.code} onChange={set('code')} />
        <TextField label={t('settings.dept.nameSw')} value={form.sw} onChange={set('sw')} />
        <TextField label={t('settings.dept.nameEn')} value={form.en} onChange={set('en')} />
        <TextField
          label={t('leadership.maxHolders')}
          hint={t('leadership.maxHint')}
          inputMode="numeric"
          value={form.max}
          onChange={set('max')}
        />
        {problem && <Alert tone="error">{problem}</Alert>}
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('leadership.addPosition')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
