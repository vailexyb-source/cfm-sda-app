import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatMoney } from '../../lib/format'
import { useEnumLabel, useEnumOptions } from '../members/labels'
import {
  ASSET_STATUSES,
  useAssets,
  useCategories,
  useDepartmentName,
  type AssetStatus,
} from './api'
import { AssetFormDialog } from './AssetFormDialog'
import { AssetStatusPill, ExpiryBadge } from './parts'

const IN_USE: AssetStatus[] = ['ACTIVE', 'UNDER_REPAIR', 'LOST', 'PENDING_DISPOSAL']

/** Mali: the asset register (BR-AST-01, BR-AST-03, BR-AST-07). */
export function AssetsPage() {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const errorMessage = useErrorMessage()
  const departmentName = useDepartmentName()
  const canManage = useCan('assets.manage')
  const categories = useCategories()
  const statusOptions = useEnumOptions('assetStatus', ASSET_STATUSES)
  const [text, setText] = useState('')
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState('')
  // The dashboard links here with ?expiring=1.
  const [params] = useSearchParams()
  const [expiring, setExpiring] = useState(params.get('expiring') === '1')
  const [creating, setCreating] = useState(false)
  const assets = useAssets({
    q: text.trim() || undefined,
    category_id: category ? Number(category) : undefined,
    status: status ? [status as AssetStatus] : IN_USE,
    expiring: expiring || undefined,
  })
  const alertDays = assets.data?.expiry_alert_days ?? 30
  const items = assets.data?.items ?? []

  return (
    <>
      <PageHeader
        title={t('assets.title')}
        subtitle={t('assets.explain')}
        actions={
          <>
            {canManage && <Button onClick={() => setCreating(true)}>{t('assets.new')}</Button>}
            <Link
              to="/asset-disposals"
              className="text-brand-700 self-center text-sm hover:underline"
            >
              {t('assets.disposals')}
            </Link>
          </>
        }
      />
      {creating && <AssetFormDialog asset={null} onClose={() => setCreating(false)} />}
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <TextField
          label={t('assets.search')}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <Select
          label={t('assets.category')}
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          options={[
            { value: '', label: t('common.all') },
            ...(categories.data ?? []).map((c) => ({ value: String(c.id), label: c.name })),
          ]}
        />
        <Select
          label={t('assets.status')}
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          options={[{ value: '', label: t('assets.inUse') }, ...statusOptions]}
        />
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input
            type="checkbox"
            checked={expiring}
            onChange={(e) => setExpiring(e.target.checked)}
          />
          {t('assets.expiringOnly', { count: alertDays })}
        </label>
      </div>
      {assets.isError && <Alert tone="error">{errorMessage(assets.error)}</Alert>}
      {assets.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('assets.tag')}</th>
                <th className="px-3 py-2">{t('assets.name')}</th>
                <th className="px-3 py-2">{t('assets.category')}</th>
                <th className="px-3 py-2">{t('assets.department')}</th>
                <th className="px-3 py-2">{t('assets.custodian')}</th>
                <th className="px-3 py-2">{t('assets.condition')}</th>
                <th className="px-3 py-2">{t('assets.status')}</th>
                <th className="px-3 py-2">{t('assets.expiry')}</th>
                <th className="px-3 py-2 text-right">{t('assets.cost')}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.id} className="border-t border-slate-100">
                  <td className="px-3 py-2 font-mono text-xs">{a.asset_tag}</td>
                  <td className="px-3 py-2">
                    <Link to={`/assets/${a.id}`} className="text-brand-700 font-medium underline">
                      {a.name}
                    </Link>
                    {a.quantity > 1 && <span className="text-slate-500"> × {a.quantity}</span>}
                    {a.location && <div className="text-xs text-slate-500">{a.location}</div>}
                  </td>
                  <td className="px-3 py-2">{a.category.name}</td>
                  <td className="px-3 py-2">{departmentName(a.department)}</td>
                  <td className="px-3 py-2">{a.custodian?.name}</td>
                  <td className="px-3 py-2">{label('condition', a.condition)}</td>
                  <td className="px-3 py-2">
                    <AssetStatusPill status={a.status} />
                  </td>
                  <td className="px-3 py-2">
                    <ExpiryBadge asset={a} alertDays={alertDays} />
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatMoney(a.cost)}</td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-3 py-6 text-center text-slate-500">
                    {t('assets.none')}
                  </td>
                </tr>
              )}
            </tbody>
            <tfoot>
              <tr className="border-t border-slate-200 bg-slate-50 font-medium">
                <td colSpan={8} className="px-3 py-2" data-testid="asset-total">
                  {t('assets.totalValue', { count: items.length })}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {formatMoney(assets.data.total_cost)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </>
  )
}
