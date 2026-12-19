import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDateTime, formatMoney } from '../../lib/format'
import { MAX_BYTES, useImports, useUpload } from './api'

/** Kuingiza Hazina: upload an old workbook, then review it before it goes in (BR-ADM-04). */
export function ImportsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const imports = useImports()
  const upload = useUpload()
  const input = useRef<HTMLInputElement>(null)
  const [tooLarge, setTooLarge] = useState(false)

  const send = (file: File | undefined) => {
    if (!file) return
    setTooLarge(file.size > MAX_BYTES)
    if (file.size > MAX_BYTES) return
    upload.mutate(file, { onSuccess: (job) => void navigate(`/settings/imports/${job.id}`) })
  }

  return (
    <>
      <PageHeader title={t('imports.title')} subtitle={t('imports.explain')} />
      <section className="mb-6 rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-1 font-medium">{t('imports.upload')}</h2>
        <p className="mb-3 text-sm text-slate-600">{t('imports.uploadExplain')}</p>
        <input
          ref={input}
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          aria-label={t('imports.file')}
          className="block text-sm"
          onChange={(e) => send(e.target.files?.[0])}
          disabled={upload.isPending}
        />
        {upload.isPending && <p className="mt-2 text-sm text-slate-600">{t('imports.reading')}</p>}
        {tooLarge && <Alert tone="error">{t('errors.IMPORT_FILE_TOO_LARGE')}</Alert>}
        {upload.isError && <Alert tone="error">{errorMessage(upload.error)}</Alert>}
        {upload.isError && (
          <Button
            variant="link"
            onClick={() => {
              upload.reset()
              if (input.current) input.current.value = ''
            }}
          >
            {t('imports.tryAgain')}
          </Button>
        )}
      </section>

      <h2 className="mb-2 font-medium">{t('imports.history')}</h2>
      {imports.isError && <Alert tone="error">{errorMessage(imports.error)}</Alert>}
      {imports.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('imports.file')}</th>
                <th className="px-3 py-2">{t('imports.status')}</th>
                <th className="px-3 py-2 text-right">{t('imports.weeks')}</th>
                <th className="px-3 py-2 text-right">{t('imports.receipts')}</th>
                <th className="px-3 py-2 text-right">{t('imports.total')}</th>
                <th className="px-3 py-2">{t('imports.by')}</th>
                <th className="px-3 py-2">{t('imports.when')}</th>
              </tr>
            </thead>
            <tbody>
              {imports.data.items.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-3 py-3 text-slate-500">
                    {t('imports.none')}
                  </td>
                </tr>
              )}
              {imports.data.items.map((job) => (
                <tr key={job.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">
                    <Link className="text-brand-700 underline" to={`/settings/imports/${job.id}`}>
                      {job.file_name}
                    </Link>
                  </td>
                  <td className="px-3 py-2">{t(`imports.statuses.${job.status}`)}</td>
                  <td className="px-3 py-2 text-right">{job.weeks}</td>
                  <td className="px-3 py-2 text-right">{job.receipts}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(job.total)}</td>
                  <td className="px-3 py-2">{job.created_by_name}</td>
                  <td className="px-3 py-2">{formatDateTime(job.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
