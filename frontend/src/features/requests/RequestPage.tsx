import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { ReasonDialog } from '../../components/ui/ReasonDialog'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format'
import { toCents } from '../banking/api'
import { useEnumLabel } from '../members/labels'
import { useFundRequest, useRequestAction, type FundRequestDetail, type RequestAction } from './api'
import { RequestStatusPill } from './RequestStatusPill'

export function RequestPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const request = useFundRequest(id)
  const [acting, setActing] = useState<RequestAction | null>(null)
  const english = i18n.resolvedLanguage === 'en'

  if (request.isError) return <Alert tone="error">{errorMessage(request.error)}</Alert>
  if (!request.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  const r = request.data

  return (
    <>
      <Link to="/fund-requests" className="text-brand-700 text-sm underline">
        {t('requests.all')}
      </Link>
      <PageHeader
        title={t('requests.form', { no: r.request_no })}
        subtitle={<RequestStatusPill status={r.status} />}
        actions={r.allowed.map((action) => (
          <Button
            key={action}
            variant={action.endsWith('reject') || action === 'cancel' ? 'secondary' : 'primary'}
            onClick={() => setActing(action)}
          >
            {t(`requests.actions.${action}`)}
          </Button>
        ))}
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-lg border border-slate-200 bg-white p-4 lg:col-span-2">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
            <Item label={t('requests.department')}>
              {english ? r.department_name_en : r.department_name_sw}
            </Item>
            <Item label={t('requests.applicant')}>{r.requester_name}</Item>
            <Item label={t('requests.date')}>{formatDate(r.request_date)}</Item>
            <Item label={t('requests.neededBy')}>{formatDate(r.needed_by) || '—'}</Item>
            <Item label={t('requests.amount')}>
              <span className="tabular-nums">{formatMoney(r.amount_requested)}</span>
            </Item>
            <Item label={t('requests.approved')}>
              <span className="tabular-nums" data-testid="amount-approved">
                {formatMoney(r.amount_approved) || '—'}
              </span>
            </Item>
            <div className="col-span-2">
              <dt className="text-xs text-slate-500">{t('requests.purpose')}</dt>
              <dd className="whitespace-pre-line">{r.purpose}</dd>
            </div>
          </dl>
          <h2 className="mt-6 mb-2 font-semibold">{t('requests.steps')}</h2>
          <Steps request={r} />
        </section>
        {r.context && <FundsPanel request={r} />}
      </div>
      {acting && <ActionDialog request={r} action={acting} onClose={() => setActing(null)} />}
    </>
  )
}

function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function Steps({ request }: { request: FundRequestDetail }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  return (
    <ol className="space-y-3" aria-label={t('requests.steps')}>
      {request.actions.map((a, i) => (
        <li key={i} className="border-l-4 border-slate-300 pl-3 text-sm">
          <p className="font-medium">
            {label('requestStep', a.step)}: {label('stepDecision', a.decision)}
            {a.amount && <span className="tabular-nums"> · {formatMoney(a.amount)}</span>}
          </p>
          <p className="text-xs text-slate-600">
            {a.actor_name} · {formatDateTime(a.acted_at)}
          </p>
          {a.comment && <p className="mt-1 text-slate-700">“{a.comment}”</p>}
        </li>
      ))}
    </ol>
  )
}

function FundsPanel({ request }: { request: FundRequestDetail }) {
  const { t, i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  const context = request.context!
  return (
    <section
      className="rounded-lg border border-slate-200 bg-white p-4"
      aria-label={t('requests.funds')}
    >
      <h2 className="mb-1 font-semibold">{t('requests.funds')}</h2>
      <p className="mb-3 text-xs text-slate-600">{t('requests.fundsExplain')}</p>
      <table className="w-full text-sm">
        <tbody>
          {context.local_funds.map((f) => (
            <tr
              key={f.fund_account_id}
              className={
                f.department_id === request.department_id ? 'bg-amber-50 font-semibold' : ''
              }
            >
              <td className="py-1 pr-2">{english ? f.name_en : f.name_sw}</td>
              <td className="py-1 text-right tabular-nums">{formatMoney(f.balance)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="border-t border-slate-300 font-semibold">
          <tr>
            <th scope="row" className="py-1 text-left">
              {t('requests.localTotal')}
            </th>
            <td className="py-1 text-right tabular-nums">{formatMoney(context.local_total)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  )
}

function ActionDialog({
  request,
  action,
  onClose,
}: {
  request: FundRequestDetail
  action: RequestAction
  onClose: () => void
}) {
  const { t } = useTranslation()
  const act = useRequestAction(request.id)
  const title = t(`requests.actions.${action}`)
  if (action === 'funds_check') return <FundsCheckDialog request={request} onClose={onClose} />
  if (action === 'final_approve') return <ApproveDialog request={request} onClose={onClose} />
  const required = action === 'dept_reject' || action === 'final_reject'
  return (
    <ReasonDialog
      title={title}
      required={required}
      action={title}
      onConfirm={(text) =>
        required
          ? act.mutateAsync({ action: action as 'dept_reject', comment: text })
          : act.mutateAsync({ action: action as 'dept_approve', comment: text || null })
      }
      onClose={onClose}
    />
  )
}

function FundsCheckDialog({
  request,
  onClose,
}: {
  request: FundRequestDetail
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const act = useRequestAction(request.id)
  const [comment, setComment] = useState('')
  const answer = async (available: boolean) => {
    try {
      await act.mutateAsync({ action: 'funds_check', available, comment: comment.trim() || null })
      onClose()
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('requests.actions.funds_check')} onClose={onClose}>
      <div className="space-y-4">
        <p className="text-sm text-slate-700">
          {t('requests.fundsQuestion', { amount: formatMoney(request.amount_requested) })}
        </p>
        <TextArea
          label={t('receipts.noteOptional')}
          maxLength={500}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        {act.isError && <Alert tone="error">{errorMessage(act.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button variant="secondary" disabled={act.isPending} onClick={() => void answer(false)}>
            {t('requests.fundsNo')}
          </Button>
          <Button disabled={act.isPending} onClick={() => void answer(true)}>
            {t('requests.fundsYes')}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}

function ApproveDialog({ request, onClose }: { request: FundRequestDetail; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const act = useRequestAction(request.id)
  const [amount, setAmount] = useState(request.amount_requested)
  const [comment, setComment] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const approve = async () => {
    const cents = toCents(amount)
    if (cents === null || cents <= 0) return setProblem(t('requests.amountInvalid'))
    if (cents > (toCents(request.amount_requested) ?? 0))
      return setProblem(t('errors.APPROVED_ABOVE_REQUESTED'))
    setProblem(null)
    try {
      await act.mutateAsync({
        action: 'final_approve',
        amount_approved: (cents / 100).toFixed(2),
        comment: comment.trim() || null,
      })
      onClose()
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('requests.actions.final_approve')} onClose={onClose}>
      <div className="space-y-4">
        <TextField
          label={t('requests.amountApproved')}
          hint={t('requests.amountApprovedHint', {
            amount: formatMoney(request.amount_requested),
          })}
          inputMode="decimal"
          value={amount}
          error={problem ?? undefined}
          onChange={(e) => setAmount(e.target.value)}
        />
        <TextArea
          label={t('receipts.noteOptional')}
          maxLength={500}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        {act.isError && <Alert tone="error">{errorMessage(act.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button disabled={act.isPending} onClick={() => void approve()}>
            {act.isPending ? t('common.wait') : t('requests.actions.final_approve')}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
