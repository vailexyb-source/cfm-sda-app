import { zodResolver } from '@hookform/resolvers/zod'
import { useCallback, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'
import { z } from 'zod'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chips, FilterBar } from '../../components/ui/FilterBar'
import { Pagination } from '../../components/ui/Pagination'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney, todayIso } from '../../lib/format'
import { applyServerErrors, optional, pastDate } from '../../lib/forms'
import { useEnumLabel, useEnumOptions } from '../members/labels'
import {
  BATCH_STATUSES,
  BATCH_TYPES,
  useBatches,
  useCreateBatch,
  type BatchStatus,
  type BatchType,
} from './api'
import { lastSabbath } from './grid'
import { StatusPill } from './StatusPill'

export function BatchesPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const canWrite = useCan('receipts.write')
  const [status, setStatus] = useState<BatchStatus | ''>('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const close = useCallback(() => setCreating(false), [])
  const batches = useBatches(status, page)
  const statusOptions = useEnumOptions('batchStatus', BATCH_STATUSES)

  return (
    <>
      <PageHeader
        title={t('receipts.title')}
        subtitle={t('receipts.explain')}
        actions={
          canWrite && <Button onClick={() => setCreating(true)}>{t('receipts.newBatch')}</Button>
        }
      />
      {creating && <NewBatchDialog onClose={close} />}
      <FilterBar columns="lg:grid-cols-1">
        <div className="sm:col-span-2 lg:col-span-1">
          <Chips<BatchStatus | 'ALL'>
            label={t('receipts.status')}
            items={[
              { key: 'ALL' as const, label: t('common.all') },
              ...statusOptions.map((o) => ({ key: o.value as BatchStatus, label: o.label })),
            ]}
            pressed={status || 'ALL'}
            onPick={(key) => {
              setStatus(key === 'ALL' ? '' : key)
              setPage(1)
            }}
          />
        </div>
      </FilterBar>
      {batches.isError && <Alert tone="error">{errorMessage(batches.error)}</Alert>}
      {batches.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {batches.data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('receipts.date')}</th>
                  <th className="px-3 py-2">{t('receipts.type')}</th>
                  <th className="px-3 py-2">{t('receipts.status')}</th>
                  <th className="px-3 py-2 text-right">{t('receipts.count')}</th>
                  <th className="px-3 py-2 text-right">{t('receipts.total')}</th>
                  <th className="px-3 py-2">{t('receipts.preparedBy')}</th>
                </tr>
              </thead>
              <tbody>
                {batches.data.items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-3 py-4 text-slate-600">
                      {t('receipts.noBatches')}
                    </td>
                  </tr>
                )}
                {batches.data.items.map((b) => (
                  <tr key={b.id} className="border-t border-slate-100">
                    <td className="px-3 py-2">
                      <Link to={`/receipts/${b.id}`} className="text-brand-700 hover:underline">
                        {formatDate(b.week_ending_date)}
                      </Link>
                      {b.description && (
                        <span className="ml-2 text-xs text-slate-600">{b.description}</span>
                      )}
                    </td>
                    <td className="px-3 py-2">{label('batchType', b.batch_type)}</td>
                    <td className="px-3 py-2">
                      <StatusPill status={b.status} />
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{b.totals.receipts}</td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {formatMoney(b.totals.total)}
                    </td>
                    <td className="px-3 py-2">{b.prepared_by_name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageSize={batches.data.page_size}
            total={batches.data.total}
            onPage={setPage}
          />
        </>
      )}
    </>
  )
}

const schema = z
  .object({
    week_ending_date: pastDate.refine((v) => v !== '', 'validation.required'),
    batch_type: z.enum(BATCH_TYPES),
    description: optional(200),
  })
  .refine(
    (v) =>
      v.batch_type !== 'SABBATH' || new Date(`${v.week_ending_date}T12:00:00Z`).getUTCDay() === 6,
    { path: ['week_ending_date'], message: 'receipts.notSaturday' },
  )
type Values = z.infer<typeof schema>

function NewBatchDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const create = useCreateBatch()
  const typeOptions = useEnumOptions('batchType', BATCH_TYPES)
  const [failure, setFailure] = useState<unknown>(null)
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      week_ending_date: lastSabbath(todayIso()),
      batch_type: 'SABBATH',
      description: '',
    },
  })
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const onSubmit = async (v: Values) => {
    setFailure(null)
    try {
      const batch = await create.mutateAsync({
        week_ending_date: v.week_ending_date,
        batch_type: v.batch_type as BatchType,
        description: v.description || null,
      })
      void navigate(`/receipts/${batch.id}`)
    } catch (error) {
      if (!applyServerErrors(error, setError, ['week_ending_date', 'batch_type', 'description']))
        setFailure(error)
    }
  }

  return (
    <Dialog title={t('receipts.newBatch')} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <TextField
          type="date"
          max={todayIso()}
          label={t('receipts.date')}
          hint={t('receipts.dateHint')}
          error={err('week_ending_date')}
          {...register('week_ending_date')}
        />
        <Select
          label={t('receipts.type')}
          options={typeOptions}
          error={err('batch_type')}
          {...register('batch_type')}
        />
        <TextField
          label={t('receipts.description')}
          error={err('description')}
          {...register('description')}
        />
        {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? t('common.wait') : t('common.continue')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
