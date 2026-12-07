import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Pagination } from '../../components/ui/Pagination'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { exportMembers, PAGE_SIZE, useMembers, type MemberQuery } from './api'
import { AGE_BANDS, GENDERS, STATUSES, useEnumLabel, useEnumOptions } from './labels'
import { StatusBadge } from './StatusBadge'

/** Filters live in the URL, so a filtered list can be bookmarked and Back works. */
function useMemberQuery(): [MemberQuery, (changes: Record<string, string>) => void] {
  const [params, setParams] = useSearchParams()
  const query: MemberQuery = {
    q: params.get('q') || undefined,
    status: params.get('status') ? [params.get('status') as (typeof STATUSES)[number]] : undefined,
    gender: (params.get('gender') as MemberQuery['gender']) || undefined,
    age_band: (params.get('age_band') as MemberQuery['age_band']) || undefined,
    page: Number(params.get('page')) || 1,
  }
  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    if (!('page' in changes)) next.delete('page')
    setParams(next)
  }
  return [query, update]
}

export function MembersListPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const canWrite = useCan('members.write')
  const [query, update] = useMemberQuery()
  const members = useMembers(query)
  const label = useEnumLabel()
  const [search, setSearch] = useState(query.q ?? '')
  const [exportError, setExportError] = useState<unknown>(null)
  const [exporting, setExporting] = useState(false)

  const statusOptions = useEnumOptions('status', STATUSES)
  const genderOptions = useEnumOptions('gender', GENDERS)
  const ageOptions = useEnumOptions('ageBand', AGE_BANDS)

  const onSearch = (event: FormEvent) => {
    event.preventDefault()
    update({ q: search.trim() })
  }

  const onExport = async () => {
    setExportError(null)
    setExporting(true)
    try {
      await exportMembers(query, i18n.resolvedLanguage === 'en' ? 'en' : 'sw')
    } catch (error) {
      setExportError(error)
    } finally {
      setExporting(false)
    }
  }

  return (
    <>
      <PageHeader
        title={t('members.title')}
        actions={
          <>
            <Button variant="secondary" disabled={exporting} onClick={() => void onExport()}>
              {exporting ? t('common.wait') : t('members.export')}
            </Button>
            {canWrite && (
              <Link
                to="/members/new"
                className="bg-brand-700 hover:bg-brand-900 rounded-md px-4 py-2 text-sm font-medium text-white"
              >
                {t('members.register')}
              </Link>
            )}
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <form role="search" onSubmit={onSearch} className="flex items-end gap-2">
          <TextField
            label={t('members.search')}
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('members.searchHint')}
            className="w-72"
          />
          <Button type="submit" variant="secondary">
            {t('common.search')}
          </Button>
        </form>
        <Select
          label={t('member.fields.membership_status')}
          placeholder={t('common.all')}
          options={statusOptions}
          value={query.status?.[0] ?? ''}
          onChange={(e) => update({ status: e.target.value })}
        />
        <Select
          label={t('member.fields.gender')}
          placeholder={t('common.all')}
          options={genderOptions}
          value={query.gender ?? ''}
          onChange={(e) => update({ gender: e.target.value })}
        />
        <Select
          label={t('members.ageBand')}
          placeholder={t('common.all')}
          options={ageOptions}
          value={query.age_band ?? ''}
          onChange={(e) => update({ age_band: e.target.value })}
        />
      </div>

      {exportError !== null && (
        <div className="mb-4">
          <Alert tone="error">{errorMessage(exportError)}</Alert>
        </div>
      )}
      {members.isError && <Alert tone="error">{errorMessage(members.error)}</Alert>}
      {members.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}

      {members.data && (
        <>
          <div className="mb-4 overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('member.fields.member_no')}</th>
                  <th className="px-3 py-2">{t('member.fields.full_name')}</th>
                  <th className="px-3 py-2">{t('member.fields.gender')}</th>
                  <th className="px-3 py-2">{t('member.fields.age')}</th>
                  <th className="px-3 py-2">{t('member.fields.phone')}</th>
                  <th className="px-3 py-2">{t('member.fields.household_id')}</th>
                  <th className="px-3 py-2">{t('member.fields.membership_status')}</th>
                </tr>
              </thead>
              <tbody>
                {members.data.items.map((m) => (
                  <tr key={m.id} className="border-t border-slate-100">
                    <td className="px-3 py-2 font-mono text-xs">{m.member_no}</td>
                    <td className="px-3 py-2">
                      <Link to={`/members/${m.id}`} className="text-brand-700 hover:underline">
                        {m.full_name}
                      </Link>
                    </td>
                    <td className="px-3 py-2">{label('gender', m.gender)}</td>
                    <td className="px-3 py-2">{m.age ?? ''}</td>
                    <td className="px-3 py-2">{m.phone ?? ''}</td>
                    <td className="px-3 py-2">{m.household?.name ?? ''}</td>
                    <td className="px-3 py-2">
                      <StatusBadge status={m.membership_status} />
                    </td>
                  </tr>
                ))}
                {members.data.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                      {t('members.none')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <Pagination
            page={members.data.page}
            pageSize={PAGE_SIZE}
            total={members.data.total}
            onPage={(page) => update({ page: String(page) })}
          />
        </>
      )}
    </>
  )
}
