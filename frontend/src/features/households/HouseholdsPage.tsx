import { useCallback, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Pagination } from '../../components/ui/Pagination'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { PAGE_SIZE, useHouseholds } from '../members/api'
import { HouseholdDialog } from './HouseholdDialog'

export function HouseholdsPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const errorMessage = useErrorMessage()
  const canWrite = useCan('members.write')
  const [search, setSearch] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [includeInactive, setIncludeInactive] = useState(false)
  const [creating, setCreating] = useState(false)
  const closeDialog = useCallback(() => setCreating(false), [])
  const households = useHouseholds({ q: q || undefined, include_inactive: includeInactive, page })

  const onSearch = (event: FormEvent) => {
    event.preventDefault()
    setQ(search.trim())
    setPage(1)
  }

  return (
    <>
      <PageHeader
        title={t('households.title')}
        actions={
          canWrite && <Button onClick={() => setCreating(true)}>{t('households.new')}</Button>
        }
      />
      {creating && (
        <HouseholdDialog
          onClose={closeDialog}
          onSaved={(saved) => void navigate(`/households/${saved.id}`)}
        />
      )}

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <form role="search" onSubmit={onSearch} className="flex items-end gap-2">
          <TextField
            label={t('households.search')}
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-72"
          />
          <Button type="submit" variant="secondary">
            {t('common.search')}
          </Button>
        </form>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input
            type="checkbox"
            checked={includeInactive}
            onChange={(e) => {
              setIncludeInactive(e.target.checked)
              setPage(1)
            }}
          />
          {t('households.showInactive')}
        </label>
      </div>

      {households.isError && <Alert tone="error">{errorMessage(households.error)}</Alert>}
      {households.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {households.data && (
        <>
          <div className="mb-4 overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('households.name')}</th>
                  <th className="px-3 py-2">{t('households.address')}</th>
                  <th className="px-3 py-2">{t('households.phone')}</th>
                  <th className="px-3 py-2 text-right">{t('households.memberCount')}</th>
                </tr>
              </thead>
              <tbody>
                {households.data.items.map((h) => (
                  <tr key={h.id} className="border-t border-slate-100">
                    <td className="px-3 py-2">
                      <Link to={`/households/${h.id}`} className="text-brand-700 hover:underline">
                        {h.name}
                      </Link>
                      {!h.is_active && (
                        <span className="ml-2 text-xs text-slate-500">
                          ({t('common.inactive')})
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2">{h.address ?? ''}</td>
                    <td className="px-3 py-2">{h.phone ?? ''}</td>
                    <td className="px-3 py-2 text-right">{h.member_count}</td>
                  </tr>
                ))}
                {households.data.items.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-3 py-6 text-center text-slate-500">
                      {t('households.none')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <Pagination
            page={households.data.page}
            pageSize={PAGE_SIZE}
            total={households.data.total}
            onPage={setPage}
          />
        </>
      )}
    </>
  )
}
