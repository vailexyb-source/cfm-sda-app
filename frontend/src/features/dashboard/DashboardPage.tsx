import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Alert } from '../../components/ui/Alert'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatMoney } from '../../lib/format'
import { ExpiryBadge } from '../assets/parts'
import { TODO_LINKS, useDashboard, type Dashboard } from './api'
import { TrendChart } from './TrendChart'

/** Home screen (BR-RPT-12): money at a glance, what is waiting for me, membership, and
 * assets whose expiry is near or past (BR-AST-03). */
export function DashboardPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const board = useDashboard()
  const data = board.data

  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">{t('dashboard.title')}</h1>
      {board.isError && <Alert tone="error">{errorMessage(board.error)}</Alert>}
      {board.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {data && (
        <>
          {data.money && <Periods money={data.money} />}
          <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
            {data.money && <TrendChart months={data.money.trend} />}
            <div className="space-y-6">
              <Todo board={data} />
              {data.membership && <MembershipCard membership={data.membership} />}
              {data.asset_alerts && <AssetAlertsCard alerts={data.asset_alerts} />}
            </div>
          </div>
        </>
      )}
    </section>
  )
}

function Periods({ money }: { money: NonNullable<Dashboard['money']> }) {
  const { t } = useTranslation()
  return (
    <div className="grid gap-4 md:grid-cols-3">
      {money.periods.map((p) => {
        const income = Number(p.conference) + Number(p.local)
        return (
          <article
            key={p.period}
            aria-label={t(`dashboard.period.${p.period}`)}
            className="rounded-lg border border-slate-200 bg-white p-4"
          >
            <h2 className="text-sm text-slate-600">{t(`dashboard.period.${p.period}`)}</h2>
            <p className="text-xs text-slate-500">
              {formatDate(p.first)} – {formatDate(p.last)}
            </p>
            <p className="mt-2 text-2xl font-semibold" data-testid={`income-${p.period}`}>
              {formatMoney(income)}
            </p>
            <p className="text-xs text-slate-600">{t('dashboard.income')}</p>
            <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
              <dt className="text-slate-600">{t('dashboard.series.conference')}</dt>
              <dd className="text-right tabular-nums">{formatMoney(p.conference)}</dd>
              <dt className="text-slate-600">{t('dashboard.series.local')}</dt>
              <dd className="text-right tabular-nums">{formatMoney(p.local)}</dd>
              <dt className="text-slate-600">{t('dashboard.series.spent')}</dt>
              <dd className="text-right tabular-nums">{formatMoney(p.spent)}</dd>
            </dl>
          </article>
        )
      })}
    </div>
  )
}

function Todo({ board }: { board: Dashboard }) {
  const { t } = useTranslation()
  const waiting = board.todo.filter((x) => x.count > 0)
  if (board.todo.length === 0) return null
  return (
    <section
      aria-labelledby="todo-title"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id="todo-title" className="font-semibold">
        {t('dashboard.todo')}
      </h2>
      {waiting.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">{t('dashboard.nothingWaiting')}</p>
      ) : (
        <ul className="mt-2 space-y-1 text-sm">
          {waiting.map((x) => (
            <li key={x.key}>
              <Link
                to={TODO_LINKS[x.key]}
                className="flex items-center justify-between gap-3 rounded px-2 py-1.5 hover:bg-slate-50"
              >
                <span className="text-brand-700">{t(`dashboard.todoItem.${x.key}`)}</span>
                <span className="rounded-full bg-amber-100 px-2 text-xs font-semibold text-amber-900 tabular-nums">
                  {x.count}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function MembershipCard({ membership }: { membership: NonNullable<Dashboard['membership']> }) {
  const { t } = useTranslation()
  return (
    <section
      aria-labelledby="members-title"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id="members-title" className="font-semibold">
        {t('dashboard.membership')}
      </h2>
      <p className="mt-2 text-2xl font-semibold" data-testid="members-active">
        {membership.active.toLocaleString('en')}
      </p>
      <p className="text-xs text-slate-600">{t('dashboard.activeMembers')}</p>
      <p className="mt-2 text-sm text-slate-700">
        {t('dashboard.nonMembers', { count: membership.non_members })}
      </p>
      <Link to="/members" className="text-brand-700 mt-2 inline-block text-sm hover:underline">
        {t('dashboard.viewMembers')}
      </Link>
    </section>
  )
}

/** BR-AST-03: expired (red) and soon-expiring (amber) assets, soonest first. */
function AssetAlertsCard({ alerts }: { alerts: NonNullable<Dashboard['asset_alerts']> }) {
  const { t } = useTranslation()
  const none = alerts.expired + alerts.expiring === 0
  return (
    <section
      aria-labelledby="assets-title"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id="assets-title" className="font-semibold">
        {t('dashboard.assets')}
      </h2>
      {none ? (
        <p className="mt-2 text-sm text-slate-600">
          {t('dashboard.noAssetAlerts', { count: alerts.alert_days })}
        </p>
      ) : (
        <>
          <p className="mt-2 text-sm" data-testid="asset-alerts">
            {alerts.expired > 0 && (
              <span className="mr-3 font-semibold text-red-800">
                {t('dashboard.assetsExpired', { count: alerts.expired })}
              </span>
            )}
            {alerts.expiring > 0 && (
              <span className="font-semibold text-amber-900">
                {t('dashboard.assetsExpiring', {
                  count: alerts.expiring,
                  days: alerts.alert_days,
                })}
              </span>
            )}
          </p>
          <ul className="mt-2 space-y-1 text-sm">
            {alerts.items.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2">
                <Link to={`/assets/${a.id}`} className="text-brand-700 hover:underline">
                  {a.name}
                </Link>
                <ExpiryBadge asset={a} alertDays={alerts.alert_days} />
              </li>
            ))}
          </ul>
          <Link
            to="/assets?expiring=1"
            className="text-brand-700 mt-2 inline-block text-sm hover:underline"
          >
            {t('dashboard.viewAssets')}
          </Link>
        </>
      )}
    </section>
  )
}
