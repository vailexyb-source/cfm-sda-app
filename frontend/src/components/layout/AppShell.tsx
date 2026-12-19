import { Suspense } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, useLocation } from 'react-router'

import { can, useAuth } from '../../auth/context'
import { BANKING_READERS } from '../../features/banking/api'
import { BUDGET_READERS } from '../../features/budgets/api'
import { IMPORT_ALSO_NEEDS, IMPORT_PERMISSION } from '../../features/imports/api'
import { BAPTISM_READERS } from '../../features/baptisms/api'
import { TRANSFER_READERS } from '../../features/transfers/api'
import { RECEIPT_READERS } from '../../features/receipts/api'
import { PERIOD_READERS } from '../../features/periods/api'
import { REMITTANCE_READERS } from '../../features/remittances/api'
import { REQUEST_READERS } from '../../features/requests/api'
import { FINANCIAL_REPORTS } from '../../features/reports/api'
import { REGISTER_READERS, VOUCHER_READERS } from '../../features/vouchers/api'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { NotificationsLink } from '../../features/notifications/NotificationsLink'
import { LanguageSwitch } from './LanguageSwitch'

/** One-off messages passed in navigation state, e.g. after a password change. */
type Notice = 'passwordChanged'

interface NavItem {
  to: string
  label: string
  /** Hidden from users without it; the server checks every request anyway. */
  permission?: string | readonly string[]
  /** A second permission needed as well (same options). */
  alsoNeeds?: string
  options?: { wholeChurch: boolean }
}

const NAV: NavItem[] = [
  { to: '/', label: 'nav.dashboard' },
  {
    to: '/members',
    label: 'nav.members',
    permission: 'members.read',
    options: { wholeChurch: true },
  },
  {
    to: '/transfers',
    label: 'nav.transfers',
    permission: TRANSFER_READERS,
    options: { wholeChurch: true },
  },
  {
    to: '/baptisms',
    label: 'nav.baptisms',
    permission: BAPTISM_READERS,
    options: { wholeChurch: true },
  },
  {
    to: '/households',
    label: 'nav.households',
    permission: 'members.read',
    options: { wholeChurch: true },
  },
  {
    to: '/reports/membership',
    label: 'nav.membershipReports',
    permission: 'members.read',
    options: { wholeChurch: true },
  },
  { to: '/my-giving', label: 'nav.myGiving', permission: 'giving.own' },
  {
    to: '/reports/giving',
    label: 'nav.givingStatement',
    permission: 'giving.read',
    options: { wholeChurch: true },
  },
  { to: '/leadership', label: 'nav.leadership' },
  { to: '/assets', label: 'nav.assets', permission: 'assets.read' },
  { to: '/reports/assets', label: 'nav.assetReports', permission: 'assets.read' },
  { to: '/receipts', label: 'nav.receipts', permission: RECEIPT_READERS },
  { to: '/fund-requests', label: 'nav.requests', permission: REQUEST_READERS },
  { to: '/vouchers', label: 'nav.vouchers', permission: VOUCHER_READERS },
  { to: '/deposits', label: 'nav.deposits', permission: BANKING_READERS },
  { to: '/banking', label: 'nav.banking', permission: BANKING_READERS },
  {
    to: '/remittances',
    label: 'nav.remittances',
    permission: REMITTANCE_READERS,
    options: { wholeChurch: true },
  },
  {
    to: '/bank-balances',
    label: 'nav.bankBalances',
    permission: REMITTANCE_READERS,
    options: { wholeChurch: true },
  },
  {
    to: '/reports/monthly',
    label: 'nav.monthlyReport',
    permission: FINANCIAL_REPORTS,
    options: { wholeChurch: true },
  },
  { to: '/budgets', label: 'nav.budgets', permission: BUDGET_READERS },
  {
    to: '/reports/income-expenditure',
    label: 'nav.incomeExpenditure',
    permission: FINANCIAL_REPORTS,
    options: { wholeChurch: true },
  },
  { to: '/reports/expenditure', label: 'nav.expenditure', permission: REGISTER_READERS },
  {
    to: '/reports/remittance',
    label: 'nav.remittanceStatement',
    permission: REMITTANCE_READERS,
    options: { wholeChurch: true },
  },
  {
    to: '/periods',
    label: 'nav.periods',
    permission: PERIOD_READERS,
    options: { wholeChurch: true },
  },
  { to: '/finance/categories', label: 'nav.categories', permission: 'finance.config' },
  { to: '/finance/funds', label: 'nav.funds', permission: 'finance.config' },
  {
    to: '/finance/proposals',
    label: 'nav.proposals',
    permission: ['finance.config', 'finance.config_approve'],
  },
  {
    to: '/finance/bank-accounts',
    label: 'nav.bankAccounts',
    permission: ['finance.config', 'banking.manage'],
  },
  {
    to: '/finance/opening-balances',
    label: 'nav.openingBalances',
    permission: ['finance.config', 'reports.financial'],
    options: { wholeChurch: true },
  },
  { to: '/settings/users', label: 'nav.users', permission: 'users.manage' },
  { to: '/settings/audit-log', label: 'nav.auditLog', permission: 'audit.read' },
  {
    to: '/settings/imports',
    label: 'nav.imports',
    permission: IMPORT_PERMISSION,
    alsoNeeds: IMPORT_ALSO_NEEDS,
    options: { wholeChurch: true },
  },
  { to: '/settings/church', label: 'nav.churchProfile', permission: 'settings.manage' },
  { to: '/settings/departments', label: 'nav.departments', permission: 'settings.manage' },
  { to: '/settings/positions', label: 'nav.positions', permission: 'leadership.manage' },
  {
    to: '/settings/asset-categories',
    label: 'nav.assetCategories',
    permission: 'assets.manage',
  },
]

export function AppShell() {
  const { t } = useTranslation()
  const { state, signOut } = useAuth()
  const location = useLocation()
  const notice = (location.state as { notice?: Notice } | null)?.notice
  const me = state.status === 'signedIn' ? state.me : null

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="bg-brand-900 hidden w-60 shrink-0 text-white md:block">
        <div className="px-5 py-4">
          <p className="text-lg font-semibold">{t('app.name')}</p>
          <p className="text-brand-100 text-xs">{t('app.church')}</p>
        </div>
        <nav aria-label={t('nav.main')} className="space-y-1 px-2">
          {NAV.filter(
            (item) =>
              me &&
              (!item.permission || can(me, item.permission, item.options)) &&
              (!item.alsoNeeds || can(me, item.alsoNeeds, item.options)),
          ).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `block rounded-md px-3 py-2 text-sm ${isActive ? 'bg-brand-700' : 'hover:bg-brand-700/60'}`
              }
            >
              {t(item.label)}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-end gap-4 border-b border-slate-200 bg-white px-6 py-2 text-sm">
          <LanguageSwitch />
          {me && (
            <>
              <NotificationsLink />
              <span className="text-slate-700" title={me.username}>
                {me.full_name}
              </span>
              <Link to="/password" className="text-brand-700 hover:underline">
                {t('auth.changePassword')}
              </Link>
              {!me.mfa_enabled && (
                <Link to="/mfa-setup" className="text-brand-700 hover:underline">
                  {t('mfa.turnOn')}
                </Link>
              )}
            </>
          )}
          <Button variant="secondary" onClick={() => void signOut()}>
            {t('auth.signOut')}
          </Button>
        </header>
        <main className="flex-1 p-6">
          {notice === 'passwordChanged' && (
            <div className="mb-4">
              <Alert tone="success">{t('auth.passwordChanged')}</Alert>
            </div>
          )}
          <Suspense fallback={<p className="text-sm text-slate-600">{t('common.loading')}</p>}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  )
}
