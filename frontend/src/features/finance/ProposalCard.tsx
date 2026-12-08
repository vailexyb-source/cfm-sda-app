import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useAuth, useCan } from '../../auth/context'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { TextArea } from '../../components/ui/TextArea'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatDateTime } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { useDecide, type Decision, type Proposal } from './api'
import { SplitSummary } from './SplitSummary'

const STATUS_TONE: Record<Proposal['status'], string> = {
  PENDING: 'bg-amber-100 text-amber-900',
  APPROVED: 'bg-green-100 text-green-800',
  REJECTED: 'bg-red-100 text-red-800',
  CANCELLED: 'bg-slate-200 text-slate-700',
}

/** A split proposal: current against proposed, and the decision buttons the user may use. */
export function ProposalCard({
  proposal: p,
  showCategory = false,
}: {
  proposal: Proposal
  showCategory?: boolean
}) {
  const { t, i18n } = useTranslation()
  const label = useEnumLabel()
  const { state } = useAuth()
  const canApprove = useCan('finance.config_approve')
  const canConfigure = useCan('finance.config')
  const [decision, setDecision] = useState<Decision | null>(null)
  const close = useCallback(() => setDecision(null), [])
  const me = state.status === 'signedIn' ? state.me.id : null
  const pending = p.status === 'PENDING'
  const english = i18n.resolvedLanguage === 'en'

  return (
    <article
      aria-label={t('finance.proposals.cardLabel', {
        category: english ? p.category_name_en : p.category_name_sw,
      })}
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          {showCategory && (
            <h3 className="font-semibold">{english ? p.category_name_en : p.category_name_sw}</h3>
          )}
          <p className="text-sm text-slate-600">
            {t('finance.proposals.from', { date: formatDate(p.effective_from) })} ·{' '}
            {t('finance.proposals.by', {
              name: p.proposed_by_name,
              date: formatDateTime(p.created_at),
            })}
          </p>
        </div>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_TONE[p.status]}`}>
          {label('proposalStatus', p.status)}
        </span>
      </header>
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        {pending && (
          <div>
            <dt className="text-xs text-slate-500">{t('finance.categories.currentSplit')}</dt>
            <dd>
              <SplitSummary rules={p.current_rules} />
            </dd>
          </div>
        )}
        <div>
          <dt className="text-xs text-slate-500">{t('finance.proposals.proposed')}</dt>
          <dd>
            <SplitSummary rules={p.lines} />
          </dd>
        </div>
        <div className="sm:col-span-2">
          <dt className="text-xs text-slate-500">{t('finance.proposals.reason')}</dt>
          <dd className="whitespace-pre-line">{p.reason}</dd>
        </div>
        {!pending && (p.decided_by_name || p.decision_note) && (
          <div className="sm:col-span-2">
            <dt className="text-xs text-slate-500">{t('finance.proposals.decision')}</dt>
            <dd>
              {p.decided_by_name && `${p.decided_by_name} · `}
              {formatDateTime(p.decided_at)}
              {p.decision_note && <span className="block">{p.decision_note}</span>}
            </dd>
          </div>
        )}
      </dl>
      {pending && (
        <div className="mt-4 flex flex-wrap gap-2">
          {canApprove && me !== p.proposed_by && (
            <>
              <Button onClick={() => setDecision('approve')}>
                {t('finance.proposals.approve')}
              </Button>
              <Button variant="secondary" onClick={() => setDecision('reject')}>
                {t('finance.proposals.reject')}
              </Button>
            </>
          )}
          {canConfigure && (
            <Button variant="secondary" onClick={() => setDecision('cancel')}>
              {t('finance.proposals.withdraw')}
            </Button>
          )}
          {canApprove && me === p.proposed_by && (
            <p className="text-xs text-slate-600">{t('finance.proposals.ownProposal')}</p>
          )}
        </div>
      )}
      {decision && <DecisionDialog proposal={p} decision={decision} onClose={close} />}
    </article>
  )
}

function DecisionDialog({
  proposal,
  decision,
  onClose,
}: {
  proposal: Proposal
  decision: Decision
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const decide = useDecide(proposal.id)
  const [note, setNote] = useState('')
  const [missing, setMissing] = useState(false)
  const titles: Record<Decision, string> = {
    approve: t('finance.proposals.approve'),
    reject: t('finance.proposals.reject'),
    cancel: t('finance.proposals.withdraw'),
  }

  const submit = async () => {
    // A rejection says why, so the treasurer can correct the proposal.
    if (decision === 'reject' && note.trim() === '') {
      setMissing(true)
      return
    }
    try {
      await decide.mutateAsync({ decision, note: note.trim() || null })
      onClose()
    } catch {
      // shown below from decide.error
    }
  }

  return (
    <Dialog title={titles[decision]} onClose={onClose}>
      <div className="space-y-4">
        {decision === 'approve' && (
          <Alert tone="warning">
            {t('finance.proposals.approveWarning', { date: formatDate(proposal.effective_from) })}
          </Alert>
        )}
        <TextArea
          label={
            decision === 'reject' ? t('finance.proposals.rejectNote') : t('finance.proposals.note')
          }
          value={note}
          onChange={(e) => {
            setNote(e.target.value)
            setMissing(false)
          }}
          error={missing ? t('validation.required') : undefined}
          maxLength={500}
        />
        {decide.isError && <Alert tone="error">{errorMessage(decide.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button disabled={decide.isPending} onClick={() => void submit()}>
            {decide.isPending ? t('common.wait') : titles[decision]}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
