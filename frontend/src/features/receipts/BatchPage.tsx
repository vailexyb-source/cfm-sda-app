import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ApiProblem } from '../../api/client'
import { useAuth, useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { ReasonDialog } from '../../components/ui/ReasonDialog'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import {
  draftKey,
  fingerprint,
  readDraft,
  removeDraft,
  writeDraft,
  type StoredDraft,
} from '../../lib/drafts'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import {
  useBatch,
  usePost,
  useReject,
  useSaveGrid,
  useSubmit,
  useVerify,
  useVoid,
  type BatchDetail,
  type Receipt,
} from './api'
import { CashCountPanel } from './CashCountPanel'
import {
  amountOk,
  fromReceipt,
  groupColumns,
  isBlank,
  restored,
  toGridRow,
  withTrailingBlank,
  type Draft,
} from './grid'
import { ReceiptGrid } from './ReceiptGrid'
import { StatusPill } from './StatusPill'

export function BatchPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const batch = useBatch(id)
  if (batch.isError) return <Alert tone="error">{errorMessage(batch.error)}</Alert>
  if (!batch.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  // Keyed by batch: moving to another batch starts with its own rows.
  return <BatchView key={batch.data.id} batch={batch.data} />
}

function BatchView({ batch }: { batch: BatchDetail }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const errorMessage = useErrorMessage()
  const { state } = useAuth()
  const myId = state.status === 'signedIn' ? state.me.id : null
  const canWrite = useCan('receipts.write')
  const canVerify = useCan('receipts.verify')
  const canPost = useCan('receipts.post')
  const canVoid = useCan('receipts.void')

  const editable = canWrite && (batch.status === 'DRAFT' || batch.status === 'REJECTED')
  const checker = canVerify && batch.status === 'SUBMITTED' && myId !== batch.prepared_by

  // Rows typed but not saved are kept on this device (G25) until the save succeeds. They
  // come back by themselves when the batch is as it was when they were typed; when it
  // changed since (someone else saved it), restoring would replace that, so it is offered.
  const storageKey = myId === null ? null : draftKey(myId, `batch.${batch.id}`)
  const base = useMemo(() => fingerprint(batch.receipts), [batch.receipts])
  const [kept, setKept] = useState<KeptDraft | null>(() => {
    const stored = storageKey ? readDraft<Draft[]>(storageKey) : null
    if (!stored || stored.data.length === 0) return null
    if (!editable) return { ...stored, state: 'lost' }
    return { ...stored, state: stored.base === base ? 'restored' : 'changed' }
  })
  const [rows, setRows] = useState<Draft[]>(() =>
    kept?.state === 'restored'
      ? restored(kept.data)
      : withTrailingBlank(batch.receipts.map(fromReceipt)),
  )
  const [dirty, setDirty] = useState(kept?.state === 'restored')
  const [keepFailed, setKeepFailed] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [errorKey, setErrorKey] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [dialog, setDialog] = useState<'reject' | 'verify' | Receipt | null>(null)
  const closeDialog = useCallback(() => setDialog(null), [])

  const save = useSaveGrid(batch.id)
  const submit = useSubmit(batch.id)
  const post = usePost(batch.id)

  const keep = (next: Draft[]) => {
    if (!storageKey) return
    const typed = next.filter((r) => !isBlank(r))
    setKeepFailed(!writeDraft(storageKey, base, typed))
  }

  const forget = () => {
    if (storageKey) removeDraft(storageKey)
    setKept(null)
  }

  const changeRows = (next: Draft[]) => {
    setRows(next)
    setDirty(true)
    setSaved(false)
    // While an older draft waits for a decision, it is not overwritten.
    if (kept?.state !== 'changed') keep(next)
  }

  const restoreKept = () => {
    if (!kept) return
    const next = restored(kept.data)
    setRows(next)
    setDirty(true)
    setSaved(false)
    setKept({ ...kept, state: 'restored' })
    keep(next)
  }

  const discardKept = () => {
    if (kept?.state === 'restored') {
      setRows(withTrailingBlank(batch.receipts.map(fromReceipt)))
      setDirty(false)
    }
    forget()
  }

  const onSave = async () => {
    setFailure(null)
    setErrorKey(null)
    const sent = rows.filter((r) => !isBlank(r))
    if (sent.some((r) => Object.values(r.lines).some((v) => !amountOk(v)))) {
      setFailure(new ApiProblem({ status: 400, code: 'AMOUNT_INVALID', title: '' }))
      return
    }
    try {
      const detail = await save.mutateAsync(sent.map(toGridRow))
      // The server's rows (numbers, names, splits) replace what was typed.
      setRows(withTrailingBlank(detail.receipts.map(fromReceipt)))
      setDirty(false)
      setSaved(true)
      forget()
    } catch (error) {
      if (error instanceof ApiProblem && error.problem.row) {
        setErrorKey(sent[error.problem.row - 1]?.key ?? null)
      }
      setFailure(error)
    }
  }

  const act = async (call: () => Promise<unknown>) => {
    setFailure(null)
    setSaved(false)
    try {
      await call()
    } catch (error) {
      setFailure(error)
    }
  }

  const rowError =
    failure instanceof ApiProblem && failure.problem.row
      ? t('receipts.rowError', { row: failure.problem.row, message: errorMessage(failure) })
      : null
  const totals = batch.totals
  const { all } = groupColumns(batch.categories)

  return (
    <>
      <PageHeader
        title={`${label('batchType', batch.batch_type)} · ${formatDate(batch.week_ending_date)}`}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <StatusPill status={batch.status} />
            {batch.description}
            <span>
              {t('receipts.preparedByName', { name: batch.prepared_by_name })}
              {batch.verified_by_name &&
                ` · ${t('receipts.verifiedByName', { name: batch.verified_by_name })}`}
              {batch.posted_by_name &&
                ` · ${t('receipts.postedByName', {
                  name: batch.posted_by_name,
                  at: formatDateTime(batch.posted_at),
                })}`}
            </span>
          </span>
        }
        actions={
          <Link to="/receipts" className="text-brand-700 text-sm hover:underline">
            {t('receipts.allBatches')}
          </Link>
        }
      />

      {batch.status === 'REJECTED' && batch.rejection_reason && (
        <div className="mb-4">
          <Alert tone="warning">
            {t('receipts.rejectedBecause', { reason: batch.rejection_reason })}
          </Alert>
        </div>
      )}

      {kept && (
        <div className="mb-4">
          <KeptNotice
            kept={kept}
            count={kept.data.length}
            onRestore={restoreKept}
            onDiscard={discardKept}
          />
        </div>
      )}
      {keepFailed && (
        <div className="mb-4">
          <Alert tone="warning">{t('receipts.drafts.notKept')}</Alert>
        </div>
      )}

      {editable ? (
        <>
          {all.length === 0 && <Alert tone="warning">{t('receipts.noCategories')}</Alert>}
          <ReceiptGrid
            categories={batch.categories}
            rows={rows}
            onRows={changeRows}
            errorKey={errorKey}
          />
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button onClick={() => void onSave()} disabled={save.isPending || !dirty}>
              {save.isPending ? t('common.wait') : t('receipts.saveGrid')}
            </Button>
            {dirty && <span className="text-sm text-amber-800">{t('receipts.unsaved')}</span>}
            {saved && <span className="text-sm text-green-800">{t('common.saved')}</span>}
          </div>
        </>
      ) : (
        <ReceiptTable
          batch={batch}
          canVoid={canVoid && batch.status === 'POSTED'}
          onVoid={(r) => setDialog(r)}
        />
      )}

      {(rowError || failure !== null) && (
        <div className="mt-3">
          <Alert tone="error">{rowError ?? errorMessage(failure)}</Alert>
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section
          aria-labelledby="totals"
          className="rounded-lg border border-slate-200 bg-white p-4"
        >
          <h2 id="totals" className="mb-3 font-semibold">
            {t('receipts.batchTotals')}
          </h2>
          <dl className="grid grid-cols-2 gap-y-1 text-sm">
            <dt>{t('receipts.count')}</dt>
            <dd className="text-right tabular-nums">{totals.receipts}</dd>
            <dt>{label('fundType', 'CONFERENCE')}</dt>
            <dd className="text-right tabular-nums">{formatMoney(totals.conference)}</dd>
            <dt>{label('fundType', 'LOCAL')}</dt>
            <dd className="text-right tabular-nums">{formatMoney(totals.local)}</dd>
            <dt className="font-semibold">{t('receipts.total')}</dt>
            <dd className="text-right font-semibold tabular-nums" data-testid="batch-total">
              {formatMoney(totals.total)}
            </dd>
          </dl>
          {dirty && <p className="mt-2 text-xs text-slate-600">{t('receipts.totalsAfterSave')}</p>}
        </section>
        <CashCountPanel
          batch={batch}
          editable={
            (canWrite || canVerify) && ['DRAFT', 'REJECTED', 'SUBMITTED'].includes(batch.status)
          }
        />
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        {editable && (
          <Button
            onClick={() => void act(() => submit.mutateAsync(undefined))}
            disabled={dirty || totals.receipts === 0 || submit.isPending}
            title={dirty ? t('receipts.saveFirst') : undefined}
          >
            {t('receipts.submit')}
          </Button>
        )}
        {checker && (
          <>
            <Button onClick={() => setDialog('verify')}>{t('receipts.verify')}</Button>
            <Button variant="secondary" onClick={() => setDialog('reject')}>
              {t('receipts.reject')}
            </Button>
          </>
        )}
        {canVerify && batch.status === 'SUBMITTED' && myId === batch.prepared_by && (
          <p className="text-sm text-slate-600">{t('receipts.anotherChecks')}</p>
        )}
        {canPost && batch.status === 'VERIFIED' && (
          <Button
            onClick={() => void act(() => post.mutateAsync(undefined))}
            disabled={post.isPending}
          >
            {t('receipts.post')}
          </Button>
        )}
      </div>

      {dialog === 'verify' && <VerifyDialog batch={batch} onClose={closeDialog} />}
      {dialog === 'reject' && <RejectDialog batchId={batch.id} onClose={closeDialog} />}
      {dialog !== null && typeof dialog === 'object' && (
        <VoidDialog batchId={batch.id} receipt={dialog} onClose={closeDialog} />
      )}
    </>
  )
}

type KeptDraft = StoredDraft<Draft[]> & { state: 'restored' | 'changed' | 'lost' }

function KeptNotice({
  kept,
  count,
  onRestore,
  onDiscard,
}: {
  kept: KeptDraft
  count: number
  onRestore: () => void
  onDiscard: () => void
}) {
  const { t } = useTranslation()
  const at = formatDateTime(kept.savedAt)
  if (kept.state === 'lost') {
    return (
      <Alert tone="warning">
        <span className="flex flex-wrap items-center gap-3">
          {t('receipts.drafts.lost', { count, at })}
          <Button variant="secondary" onClick={onDiscard}>
            {t('receipts.drafts.dismiss')}
          </Button>
        </span>
      </Alert>
    )
  }
  const changed = kept.state === 'changed'
  return (
    <Alert tone={changed ? 'warning' : 'info'}>
      <span className="flex flex-wrap items-center gap-3">
        {changed
          ? t('receipts.drafts.changed', { count, at })
          : t('receipts.drafts.restored', { count, at })}
        {changed && <Button onClick={onRestore}>{t('receipts.drafts.restore')}</Button>}
        <Button variant="secondary" onClick={onDiscard}>
          {t('receipts.drafts.discard')}
        </Button>
      </span>
    </Alert>
  )
}

function ReceiptTable({
  batch,
  canVoid,
  onVoid,
}: {
  batch: BatchDetail
  canVoid: boolean
  onVoid: (r: Receipt) => void
}) {
  const { t, i18n } = useTranslation()
  const label = useEnumLabel()
  const { all } = groupColumns(batch.categories)
  const english = i18n.resolvedLanguage === 'en'
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-100 text-left text-slate-700">
          <tr>
            <th className="px-2 py-1">{t('receipts.sno')}</th>
            <th className="px-2 py-1">{t('receipts.receiptNo')}</th>
            <th className="px-2 py-1">{t('receipts.giver')}</th>
            {all.map((c) => (
              <th
                key={c.id}
                className={`px-2 py-1 text-xs ${c.grid_group === 'CONFERENCE' ? 'bg-sky-50' : 'bg-amber-50'}`}
              >
                {english ? c.name_en : c.name_sw}
              </th>
            ))}
            <th className="px-2 py-1 text-right">{t('receipts.total')}</th>
            <th className="px-2 py-1">{t('receipts.payment')}</th>
            <th className="px-2 py-1">
              <span className="sr-only">{t('receipts.void')}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {batch.receipts.map((r) => {
            const isVoid = r.status === 'VOID'
            return (
              <tr
                key={r.id}
                className={`border-t border-slate-100 ${isVoid ? 'text-slate-400 line-through' : ''}`}
              >
                <td className="px-2 py-1 tabular-nums">{r.line_no}</td>
                <td className="px-2 py-1 font-mono text-xs">{r.receipt_no}</td>
                <td className="px-2 py-1">
                  {r.giver_name}
                  <span className="ml-1 text-xs text-slate-500">
                    ({label('giverType', r.giver_type)})
                  </span>
                </td>
                {all.map((c) => (
                  <td key={c.id} className="px-2 py-1 text-right tabular-nums">
                    {formatMoney(r.lines[String(c.id)])}
                  </td>
                ))}
                <td className="px-2 py-1 text-right font-medium tabular-nums">
                  {formatMoney(r.total_amount)}
                </td>
                <td className="px-2 py-1">
                  {label('paymentMethod', r.payment_method)}
                  {r.payment_ref && <span className="ml-1 text-xs">{r.payment_ref}</span>}
                </td>
                <td className="px-2 py-1 no-underline">
                  {isVoid ? (
                    <span className="text-xs" title={r.void_reason ?? ''}>
                      {t('receipts.voided', { name: r.voided_by_name ?? '' })}
                    </span>
                  ) : (
                    canVoid && (
                      <Button variant="link" onClick={() => onVoid(r)}>
                        {t('receipts.void')}
                      </Button>
                    )
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function VerifyDialog({ batch, onClose }: { batch: BatchDetail; onClose: () => void }) {
  const { t } = useTranslation()
  const verify = useVerify(batch.id)
  const difference = Number(batch.totals.difference ?? 0)
  return (
    <ReasonDialog
      title={t('receipts.verify')}
      intro={
        batch.totals.difference === null
          ? t('receipts.countFirst')
          : difference !== 0
            ? t('receipts.differenceNote', { amount: formatMoney(difference) })
            : t('receipts.verifyIntro')
      }
      required={difference !== 0}
      action={t('receipts.verify')}
      onConfirm={(note) => verify.mutateAsync(note || null)}
      onClose={onClose}
    />
  )
}

function RejectDialog({ batchId, onClose }: { batchId: number; onClose: () => void }) {
  const { t } = useTranslation()
  const reject = useReject(batchId)
  return (
    <ReasonDialog
      title={t('receipts.reject')}
      intro={t('receipts.rejectIntro')}
      required
      action={t('receipts.reject')}
      onConfirm={(reason) => reject.mutateAsync(reason)}
      onClose={onClose}
    />
  )
}

function VoidDialog({
  batchId,
  receipt,
  onClose,
}: {
  batchId: number
  receipt: Receipt
  onClose: () => void
}) {
  const { t } = useTranslation()
  const voidReceipt = useVoid(batchId)
  return (
    <ReasonDialog
      title={t('receipts.voidTitle', { no: receipt.receipt_no })}
      intro={t('receipts.voidIntro', {
        name: receipt.giver_name,
        amount: formatMoney(receipt.total_amount),
      })}
      required
      action={t('receipts.void')}
      onConfirm={(reason) => voidReceipt.mutateAsync({ receiptId: receipt.id, reason })}
      onClose={onClose}
    />
  )
}
