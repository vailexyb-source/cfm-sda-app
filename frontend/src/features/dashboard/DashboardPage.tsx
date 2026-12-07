import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { api, unwrap } from '../../api/client'

export function DashboardPage() {
  const { t } = useTranslation()
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => unwrap(api.GET('/api/v1/health')),
    retry: false,
  })

  const status = health.isPending
    ? t('dashboard.apiChecking')
    : health.data?.status === 'ok'
      ? t('dashboard.apiOk')
      : t('dashboard.apiDown')

  return (
    <section>
      <h1 className="text-2xl font-semibold">{t('dashboard.title')}</h1>
      <div className="mt-4 inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm">
        <span className="text-slate-500">{t('dashboard.apiStatus')}:</span>
        <span role="status">{status}</span>
      </div>
    </section>
  )
}
