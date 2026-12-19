import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { FilterBar } from '../../components/ui/FilterBar'
import { Pagination } from '../../components/ui/Pagination'
import { Select } from '../../components/ui/Select'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney } from '../../lib/format'
import { useEnumOptions } from '../members/labels'
import { REQUEST_STATUSES, useFundRequests, type RequestStatus, type RequestView } from './api'
import { NewRequestDialog } from './NewRequestDialog'
import { RequestStatusPill } from './RequestStatusPill'

const VIEWS: RequestView[] = ['awaiting', 'mine', 'all']

export function RequestsPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const canCreate = useCan('requests.create')
  const [params, setParams] = useSearchParams()
  const view = (VIEWS as string[]).includes(params.get('view') ?? '')
    ? (params.get('view') as RequestView)
    : 'awaiting'
  const [status, setStatus] = useState<RequestStatus | ''>('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const requests = useFundRequests(view, status, page)
  const statusOptions = useEnumOptions('requestStatus', REQUEST_STATUSES)
  const english = i18n.resolvedLanguage === 'en'
  const closeNew = useCallback(() => setCreating(false), [])

  return (
    <>
      <PageHeader
        title={t('requests.title')}
        subtitle={t('requests.explain')}
        actions={
          canCreate && <Button onClick={() => setCreating(true)}>{t('requests.new')}</Button>
        }
      />
      {creating && (
        <NewRequestDialog
          onClose={closeNew}
          onCreated={(id) => void navigate(`/fund-requests/${id}`)}
        />
      )}
      <FilterBar columns="lg:grid-cols-[1fr_16rem]">
        <div>
          <p className="block text-sm font-medium text-slate-700">{t('requests.show')}</p>
          <div
            role="tablist"
            aria-label={t('requests.title')}
            className="mt-1 flex w-full rounded-md border border-slate-300 bg-slate-100 p-0.5 shadow-sm sm:w-fit"
          >
            {VIEWS.map((v) => (
              <button
                key={v}
                role="tab"
                aria-selected={view === v}
                className={`focus-visible:outline-brand-600 flex-1 rounded px-4 py-1.5 text-sm font-medium whitespace-nowrap transition-colors focus-visible:outline-2 sm:flex-none ${
                  view === v
                    ? 'text-brand-900 bg-white shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
                onClick={() => {
                  setParams({ view: v })
                  setPage(1)
                }}
              >
                {t(`requests.views.${v}`)}
              </button>
            ))}
          </div>
        </div>
        <Select
          label={t('requests.status')}
          placeholder={t('common.all')}
          options={statusOptions}
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as RequestStatus | '')
            setPage(1)
          }}
        />
      </FilterBar>
      {requests.isError && <Alert tone="error">{errorMessage(requests.error)}</Alert>}
      {requests.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {requests.data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('requests.number')}</th>
                  <th className="px-3 py-2">{t('requests.date')}</th>
                  <th className="px-3 py-2">{t('requests.department')}</th>
                  <th className="px-3 py-2">{t('requests.applicant')}</th>
                  <th className="px-3 py-2 text-right">{t('requests.amount')}</th>
                  <th className="px-3 py-2 text-right">{t('requests.approved')}</th>
                  <th className="px-3 py-2">{t('requests.status')}</th>
                </tr>
              </thead>
              <tbody>
                {requests.data.items.map((r) => (
                  <tr key={r.id} className="border-t border-slate-100">
                    <td className="px-3 py-2">
                      <Link
                        to={`/fund-requests/${r.id}`}
                        className="text-brand-700 font-mono underline"
                      >
                        {r.request_no}
                      </Link>
                    </td>
                    <td className="px-3 py-2">{formatDate(r.request_date)}</td>
                    <td className="px-3 py-2">
                      {english ? r.department_name_en : r.department_name_sw}
                    </td>
                    <td className="px-3 py-2">{r.requester_name}</td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {formatMoney(r.amount_requested)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {formatMoney(r.amount_approved)}
                    </td>
                    <td className="px-3 py-2">
                      <RequestStatusPill status={r.status} />
                    </td>
                  </tr>
                ))}
                {requests.data.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                      {t(view === 'awaiting' ? 'requests.nothingWaiting' : 'requests.none')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageSize={requests.data.page_size}
            total={requests.data.total}
            onPage={setPage}
          />
        </>
      )}
    </>
  )
}
