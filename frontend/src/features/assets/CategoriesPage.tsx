import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useCategories, useSaveCategory } from './api'

/** Makundi ya mali: asset categories and the codes used in asset tags (assets.manage). */
export function CategoriesPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const categories = useCategories()
  const save = useSaveCategory()
  const [adding, setAdding] = useState(false)

  return (
    <>
      <PageHeader
        title={t('assets.categories')}
        subtitle={t('assets.categoriesExplain')}
        actions={<Button onClick={() => setAdding(true)}>{t('assets.newCategory')}</Button>}
      />
      {adding && <NewCategoryDialog onClose={() => setAdding(false)} />}
      {categories.isError && <Alert tone="error">{errorMessage(categories.error)}</Alert>}
      {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
      {categories.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('settings.dept.code')}</th>
                <th className="px-3 py-2">{t('assets.categoryName')}</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {categories.data.map((c) => (
                <tr
                  key={c.id}
                  className={`border-t border-slate-100 ${c.is_active ? '' : 'text-slate-500'}`}
                >
                  <td className="px-3 py-2 font-mono text-xs">{c.code}</td>
                  <td className="px-3 py-2">
                    {c.name}
                    {!c.is_active && ` (${t('common.inactive')})`}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <Button
                      variant="link"
                      className="text-xs"
                      disabled={save.isPending}
                      onClick={() => save.mutate({ id: c.id, body: { is_active: !c.is_active } })}
                    >
                      {c.is_active ? t('leadership.retire') : t('leadership.reuse')}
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

function NewCategoryDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const save = useSaveCategory()
  const [form, setForm] = useState({ code: '', name: '' })
  const [problem, setProblem] = useState<string | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const code = form.code.trim().toUpperCase()
    if (!/^[A-Z]{2,6}$/.test(code)) return setProblem(t('assets.codeInvalid'))
    if (!form.name.trim()) return setProblem(t('validation.required'))
    setProblem(null)
    try {
      await save.mutateAsync({ id: null, body: { code, name: form.name.trim() } })
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('assets.newCategory')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <TextField
          label={t('settings.dept.code')}
          hint={t('assets.codeHint')}
          maxLength={6}
          value={form.code}
          onChange={(e) => setForm({ ...form, code: e.target.value })}
        />
        <TextField
          label={t('assets.categoryName')}
          maxLength={100}
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        {problem && <Alert tone="error">{problem}</Alert>}
        {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? t('common.wait') : t('common.save')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
