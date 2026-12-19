import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney } from '../../lib/format'
import {
  downloadList,
  type FileFormat,
  type ListReport,
  type ListSource,
  type ReportCell,
  type ReportTable,
} from './lists'

type Kind = ReportTable['columns'][number]['kind']

function shown(value: ReportCell, kind: Kind): string {
  if (value === null || value === undefined) return ''
  if (kind === 'money') return formatMoney(value)
  if (kind === 'date' && typeof value === 'string') return formatDate(value)
  if (kind === 'number' && typeof value === 'number') return value.toLocaleString('en-US')
  return String(value)
}

const RIGHT: Kind[] = ['money', 'number']

/** A printed list on screen: the same title, notes and tables as the PDF. */
export function ListReportView({ report }: { report: ListReport }) {
  const { t } = useTranslation()
  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        {report.confidential && (
          <p className="mb-2 inline-block rounded bg-red-50 px-2 py-0.5 text-xs font-bold tracking-wide text-red-700">
            {t('reports.lists.confidential')}
          </p>
        )}
        <p className="font-semibold">{report.title}</p>
        {report.period && (
          <p className="text-sm text-slate-600">
            {t('reports.lists.period')}: {report.period}
          </p>
        )}
        {report.notes.map((note) => (
          <p key={note} className="text-sm text-slate-700">
            {note}
          </p>
        ))}
      </div>
      {report.tables.map((table, i) => (
        <section
          key={`${table.title ?? report.title}-${i}`}
          aria-label={table.title ?? report.title}
          className="overflow-x-auto rounded-lg border border-slate-200 bg-white"
        >
          {table.title && <h2 className="px-4 pt-3 text-sm font-semibold">{table.title}</h2>}
          <table className="mt-2 min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-600">
              <tr>
                {table.columns.map((c) => (
                  <th
                    key={c.label}
                    scope="col"
                    className={`px-3 py-2 font-medium ${RIGHT.includes(c.kind) ? 'text-right' : ''}`}
                  >
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {table.rows.length === 0 && (
                <tr>
                  <td colSpan={table.columns.length} className="px-3 py-3 text-slate-500 italic">
                    {t('reports.lists.empty')}
                  </td>
                </tr>
              )}
              {table.rows.map((row, r) => (
                <tr key={r}>
                  {table.columns.map((c, j) => (
                    <td
                      key={c.label}
                      className={`px-3 py-1.5 ${RIGHT.includes(c.kind) ? 'text-right tabular-nums' : ''}`}
                    >
                      {shown(row[j], c.kind)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
            {table.total && (
              <tfoot className="border-t border-slate-300 bg-slate-50 font-semibold">
                <tr>
                  {table.columns.map((c, j) => (
                    <td
                      key={c.label}
                      className={`px-3 py-2 ${RIGHT.includes(c.kind) ? 'text-right tabular-nums' : ''}`}
                    >
                      {shown(table.total?.[j] ?? null, c.kind)}
                    </td>
                  ))}
                </tr>
              </tfoot>
            )}
          </table>
        </section>
      ))}
    </div>
  )
}

/** PDF and Excel buttons for a list; errors (e.g. PDF not available) show beside them. */
export function ListDownloads({
  source,
  name,
  disabled = false,
}: {
  source: ListSource
  name: string
  disabled?: boolean
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const [busy, setBusy] = useState<FileFormat | null>(null)
  const [error, setError] = useState<unknown>(null)

  async function download(format: FileFormat) {
    setBusy(format)
    setError(null)
    try {
      await downloadList(source, format, name)
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <Button
        variant="secondary"
        disabled={disabled || busy !== null}
        onClick={() => void download('pdf')}
      >
        {busy === 'pdf' ? t('reports.preparing') : t('reports.downloadPdf')}
      </Button>
      <Button
        variant="secondary"
        disabled={disabled || busy !== null}
        onClick={() => void download('xlsx')}
      >
        {busy === 'xlsx' ? t('reports.preparing') : t('reports.downloadExcel')}
      </Button>
      {error !== null && (
        <div className="basis-full">
          <Alert tone="error">{errorMessage(error)}</Alert>
        </div>
      )}
    </>
  )
}
