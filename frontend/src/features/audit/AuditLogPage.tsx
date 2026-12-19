import { Fragment, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Pagination } from '../../components/ui/Pagination'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDateTime, todayIso } from '../../lib/format'
import {
  PAGE_SIZE,
  downloadAuditLog,
  fieldChanges,
  useAuditFacets,
  useAuditLog,
  type AuditEntry,
  type AuditQuery,
} from './api'

interface Filters {
  user: string
  action: string
  type: string
  id: string
  from: string
  to: string
}
const NONE: Filters = { user: '', action: '', type: '', id: '', from: '', to: '' }

function toQuery(f: Filters): AuditQuery {
  return {
    user_id: f.user ? Number(f.user) : undefined,
    action: f.action || undefined,
    entity_type: f.type || undefined,
    entity_id: f.id.trim() || undefined,
    date_from: f.from || undefined,
    date_to: f.to || undefined,
  }
}

/** Labels for actions and record types, falling back to the code itself. */
function useLabels() {
  const { t, i18n } = useTranslation()
  return {
    action: (code: string) =>
      i18n.exists(`auditLog.actions.${code}`)
        ? t(`auditLog.actions.${code}`)
        : code.replaceAll('_', ' ').toLowerCase(),
    type: (code: string) =>
      i18n.exists(`auditLog.types.${code}`)
        ? t(`auditLog.types.${code}`)
        : code.replaceAll('_', ' '),
  }
}

/** Kumbukumbu za ukaguzi: who did what, when, and the values before and after. */
export function AuditLogPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const labels = useLabels()
  const [filters, setFilters] = useState<Filters>(NONE)
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<number | null>(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState<unknown>(null)
  const facets = useAuditFacets()
  const query = toQuery(filters)
  const log = useAuditLog(query, page)

  const set = (change: Partial<Filters>) => {
    setFilters({ ...filters, ...change })
    setPage(1)
    setOpen(null)
  }

  const download = async () => {
    setDownloading(true)
    setDownloadError(null)
    try {
      await downloadAuditLog(query, `audit-log-${todayIso()}.xlsx`)
    } catch (error) {
      setDownloadError(error)
    } finally {
      setDownloading(false)
    }
  }

  return (
    <>
      <PageHeader
        title={t('auditLog.title')}
        subtitle={t('auditLog.explain')}
        actions={
          <Button variant="secondary" disabled={downloading} onClick={() => void download()}>
            {downloading ? t('reports.preparing') : t('reports.downloadExcel')}
          </Button>
        }
      />
      {downloadError !== null && (
        <div className="mb-4">
          <Alert tone="error">{errorMessage(downloadError)}</Alert>
        </div>
      )}
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-56">
          <Select
            label={t('auditLog.user')}
            placeholder={t('auditLog.anyone')}
            value={filters.user}
            options={(facets.data?.users ?? []).map((u) => ({
              value: String(u.id),
              label: `${u.full_name} (${u.username})`,
            }))}
            onChange={(e) => set({ user: e.target.value })}
          />
        </div>
        <div className="w-48">
          <Select
            label={t('auditLog.action')}
            placeholder={t('auditLog.anyAction')}
            value={filters.action}
            options={(facets.data?.actions ?? []).map((a) => ({
              value: a,
              label: labels.action(a),
            }))}
            onChange={(e) => set({ action: e.target.value })}
          />
        </div>
        <div className="w-52">
          <Select
            label={t('auditLog.type')}
            placeholder={t('auditLog.anyType')}
            value={filters.type}
            options={(facets.data?.entity_types ?? []).map((x) => ({
              value: x,
              label: labels.type(x),
            }))}
            onChange={(e) => set({ type: e.target.value })}
          />
        </div>
        <div className="w-28">
          <TextField
            label={t('auditLog.recordId')}
            value={filters.id}
            onChange={(e) => set({ id: e.target.value })}
          />
        </div>
        <div className="w-40">
          <TextField
            type="date"
            label={t('reports.lists.from')}
            value={filters.from}
            onChange={(e) => set({ from: e.target.value })}
          />
        </div>
        <div className="w-40">
          <TextField
            type="date"
            label={t('reports.lists.to')}
            value={filters.to}
            onChange={(e) => set({ to: e.target.value })}
          />
        </div>
        <Button variant="secondary" onClick={() => set(NONE)}>
          {t('auditLog.clear')}
        </Button>
      </div>

      {log.isError && <Alert tone="error">{errorMessage(log.error)}</Alert>}
      {log.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {log.data && (
        <>
          <div className="mb-3 overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('auditLog.when')}</th>
                  <th className="px-3 py-2">{t('auditLog.user')}</th>
                  <th className="px-3 py-2">{t('auditLog.action')}</th>
                  <th className="px-3 py-2">{t('auditLog.record')}</th>
                  <th className="px-3 py-2">
                    <span className="sr-only">{t('auditLog.details')}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {log.data.items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-3 py-3 text-slate-500">
                      {t('auditLog.none')}
                    </td>
                  </tr>
                )}
                {log.data.items.map((e) => (
                  <Fragment key={e.id}>
                    <tr className="border-t border-slate-100 align-top">
                      <td className="px-3 py-2 whitespace-nowrap">
                        {formatDateTime(e.occurred_at)}
                      </td>
                      <td className="px-3 py-2">
                        {e.user_name ?? (
                          <span className="text-slate-500">{t('auditLog.system')}</span>
                        )}
                      </td>
                      <td className="px-3 py-2">{labels.action(e.action)}</td>
                      <td className="px-3 py-2">
                        {labels.type(e.entity_type)}
                        {e.entity_id && (
                          <span className="font-mono text-slate-600"> #{e.entity_id}</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          className="text-brand-700 text-xs underline"
                          aria-expanded={open === e.id}
                          onClick={() => setOpen(open === e.id ? null : e.id)}
                        >
                          {open === e.id ? t('auditLog.hide') : t('auditLog.details')}
                        </button>
                      </td>
                    </tr>
                    {open === e.id && (
                      <tr className="bg-slate-50">
                        <td colSpan={5} className="px-3 py-3">
                          <EntryDetails entry={e} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pageSize={PAGE_SIZE} total={log.data.total} onPage={setPage} />
        </>
      )}
    </>
  )
}

function EntryDetails({ entry: e }: { entry: AuditEntry }) {
  const { t } = useTranslation()
  const changes = fieldChanges(e.before_data, e.after_data)
  return (
    <div className="space-y-3">
      {changes.length === 0 ? (
        <p className="text-sm text-slate-600">{t('auditLog.noValues')}</p>
      ) : (
        <table className="min-w-full text-sm" aria-label={t('auditLog.values', { id: e.id })}>
          <thead className="text-left text-xs text-slate-600">
            <tr>
              <th className="py-1 pr-3">{t('auditLog.field')}</th>
              {e.before_data && <th className="py-1 pr-3">{t('auditLog.before')}</th>}
              {e.after_data && <th className="py-1">{t('auditLog.after')}</th>}
            </tr>
          </thead>
          <tbody>
            {changes.map((c) => (
              <tr key={c.field} className={c.changed ? 'bg-amber-50' : ''}>
                <td className="py-1 pr-3 font-mono text-xs">{c.field}</td>
                {e.before_data && <td className="py-1 pr-3 break-all">{c.before}</td>}
                {e.after_data && <td className="py-1 break-all">{c.after}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <dl className="grid gap-x-6 gap-y-1 text-xs text-slate-600 sm:grid-cols-3">
        <div>
          <dt className="inline">{t('auditLog.username')}: </dt>
          <dd className="inline font-mono">{e.username ?? '—'}</dd>
        </div>
        <div>
          <dt className="inline">{t('auditLog.ip')}: </dt>
          <dd className="inline font-mono">{e.ip_address ?? '—'}</dd>
        </div>
        <div>
          <dt className="inline">{t('auditLog.requestId')}: </dt>
          <dd className="inline font-mono">{e.request_id ?? '—'}</dd>
        </div>
        <div className="sm:col-span-3">
          <dt className="inline">{t('auditLog.device')}: </dt>
          <dd className="inline">{e.user_agent ?? '—'}</dd>
        </div>
      </dl>
    </div>
  )
}
