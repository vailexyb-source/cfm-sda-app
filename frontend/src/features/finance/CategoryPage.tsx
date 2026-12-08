import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { percent, useCategoryRules } from './api'
import { ProposalCard } from './ProposalCard'
import { ProposeDialog } from './ProposeDialog'
import { SplitSummary } from './SplitSummary'

export function CategoryPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const canConfigure = useCan('finance.config')
  const id = Number(useParams().id)
  const data = useCategoryRules(id)
  const [proposing, setProposing] = useState(false)
  const close = useCallback(() => setProposing(false), [])
  const english = i18n.resolvedLanguage === 'en'

  if (data.isError) return <Alert tone="error">{errorMessage(data.error)}</Alert>
  if (!data.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  const { category, rules, proposals } = data.data
  const pending = proposals.filter((p) => p.status === 'PENDING')
  const decided = proposals.filter((p) => p.status !== 'PENDING')

  return (
    <>
      <PageHeader
        title={english ? category.name_en : category.name_sw}
        subtitle={
          <>
            <span className="font-mono">{category.code}</span> ·{' '}
            {label('fundType', category.grid_group)}
            {!category.is_active && ` · ${t('common.inactive')}`}
          </>
        }
        actions={
          canConfigure &&
          category.is_active && (
            <Button disabled={pending.length > 0} onClick={() => setProposing(true)}>
              {t('finance.proposals.new')}
            </Button>
          )
        }
      />
      {proposing && <ProposeDialog category={category} onClose={close} />}
      <p className="mb-6 text-sm">
        <Link to="/finance/categories" className="text-brand-700 hover:underline">
          ← {t('finance.categories.title')}
        </Link>
      </p>

      <section className="mb-6 rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-2 font-semibold">{t('finance.categories.currentSplit')}</h2>
        <SplitSummary rules={category.current_rules} />
      </section>

      {pending.length > 0 && (
        <section className="mb-6 space-y-3">
          <h2 className="font-semibold">{t('finance.proposals.awaiting')}</h2>
          {pending.map((p) => (
            <ProposalCard key={p.id} proposal={p} />
          ))}
        </section>
      )}

      <section className="mb-6">
        <h2 className="mb-2 font-semibold">{t('finance.categories.history')}</h2>
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('finance.categories.from')}</th>
                <th className="px-3 py-2">{t('finance.categories.to')}</th>
                <th className="px-3 py-2">{t('finance.fund')}</th>
                <th className="px-3 py-2 text-right">{t('finance.share')}</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((r) => (
                <tr key={r.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">{formatDate(r.effective_from)}</td>
                  <td className="px-3 py-2">
                    {r.effective_to ? formatDate(r.effective_to) : t('finance.categories.open')}
                  </td>
                  <td className="px-3 py-2">
                    {english ? r.fund_name_en : r.fund_name_sw}{' '}
                    <span className="text-xs text-slate-500">
                      ({label('fundType', r.fund_type)}
                      {r.receives_remainder && `, ${t('finance.remainder')}`})
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">{percent(r.percentage)}</td>
                </tr>
              ))}
              {rules.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-3 py-6 text-center text-slate-500">
                    {t('finance.categories.noSplit')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {decided.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-semibold">{t('finance.proposals.past')}</h2>
          {decided.map((p) => (
            <ProposalCard key={p.id} proposal={p} />
          ))}
        </section>
      )}
    </>
  )
}
