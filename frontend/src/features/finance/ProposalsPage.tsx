import { useTranslation } from 'react-i18next'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useProposals } from './api'
import { ProposalCard } from './ProposalCard'

/** The pastor's list of split changes waiting for a decision (Security §4.2). */
export function ProposalsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const proposals = useProposals('PENDING')
  return (
    <>
      <PageHeader title={t('finance.proposals.title')} subtitle={t('finance.proposals.explain')} />
      {proposals.isError && <Alert tone="error">{errorMessage(proposals.error)}</Alert>}
      {proposals.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {proposals.data?.length === 0 && (
        <p className="text-sm text-slate-600">{t('finance.proposals.none')}</p>
      )}
      <div className="space-y-4">
        {proposals.data?.map((p) => (
          <ProposalCard key={p.id} proposal={p} showCategory />
        ))}
      </div>
    </>
  )
}
