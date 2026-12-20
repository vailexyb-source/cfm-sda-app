import {
  Briefcase,
  ChartColumn,
  HandHeart,
  Landmark,
  LayoutDashboard,
  type LucideIcon,
  Receipt,
  Settings,
  SlidersHorizontal,
  Users,
} from 'lucide-react'

import { can } from '../../auth/context'
import type { Schemas } from '../../api/client'
import { BANKING_READERS } from '../../features/banking/api'
import { BAPTISM_READERS } from '../../features/baptisms/api'
import { BUDGET_READERS } from '../../features/budgets/api'
import { IMPORT_ALSO_NEEDS, IMPORT_PERMISSION } from '../../features/imports/api'
import { PERIOD_READERS } from '../../features/periods/api'
import { RECEIPT_READERS } from '../../features/receipts/api'
import { REMITTANCE_READERS } from '../../features/remittances/api'
import { FINANCIAL_REPORTS } from '../../features/reports/api'
import { REQUEST_READERS } from '../../features/requests/api'
import { TRANSFER_READERS } from '../../features/transfers/api'
import { REGISTER_READERS, VOUCHER_READERS } from '../../features/vouchers/api'

export interface NavItem {
  to: string
  label: string
  /** Hidden from users without it; the server checks every request anyway. */
  permission?: string | readonly string[]
  /** A second permission needed as well (same options). */
  alsoNeeds?: string
  options?: { wholeChurch: boolean }
}

/** A link of its own at the top of the menu. */
export interface NavLinkEntry extends NavItem {
  kind: 'link'
  icon: LucideIcon
}

/** A heading that opens and closes a list of related links. */
export interface NavGroup {
  kind: 'group'
  id: string
  label: string
  icon: LucideIcon
  items: NavItem[]
}

export type NavEntry = NavLinkEntry | NavGroup

const WHOLE_CHURCH = { wholeChurch: true }

/** The main menu, grouped by the work people do rather than by screen. */
export const NAV: NavEntry[] = [
  { kind: 'link', to: '/', label: 'nav.dashboard', icon: LayoutDashboard },
  {
    kind: 'link',
    to: '/my-giving',
    label: 'nav.myGiving',
    icon: HandHeart,
    permission: 'giving.own',
  },
  {
    kind: 'group',
    id: 'membership',
    label: 'nav.group.membership',
    icon: Users,
    items: [
      { to: '/members', label: 'nav.members', permission: 'members.read', options: WHOLE_CHURCH },
      {
        to: '/households',
        label: 'nav.households',
        permission: 'members.read',
        options: WHOLE_CHURCH,
      },
      {
        to: '/transfers',
        label: 'nav.transfers',
        permission: TRANSFER_READERS,
        options: WHOLE_CHURCH,
      },
      {
        to: '/baptisms',
        label: 'nav.baptisms',
        permission: BAPTISM_READERS,
        options: WHOLE_CHURCH,
      },
    ],
  },
  {
    kind: 'group',
    id: 'income',
    label: 'nav.group.income',
    icon: Landmark,
    items: [
      { to: '/receipts', label: 'nav.receipts', permission: RECEIPT_READERS },
      { to: '/deposits', label: 'nav.deposits', permission: BANKING_READERS },
      { to: '/banking', label: 'nav.banking', permission: BANKING_READERS },
      {
        to: '/bank-balances',
        label: 'nav.bankBalances',
        permission: REMITTANCE_READERS,
        options: WHOLE_CHURCH,
      },
      {
        to: '/remittances',
        label: 'nav.remittances',
        permission: REMITTANCE_READERS,
        options: WHOLE_CHURCH,
      },
    ],
  },
  {
    kind: 'group',
    id: 'spending',
    label: 'nav.group.spending',
    icon: Receipt,
    items: [
      { to: '/fund-requests', label: 'nav.requests', permission: REQUEST_READERS },
      { to: '/vouchers', label: 'nav.vouchers', permission: VOUCHER_READERS },
      { to: '/budgets', label: 'nav.budgets', permission: BUDGET_READERS },
    ],
  },
  {
    kind: 'group',
    id: 'church',
    label: 'nav.group.church',
    icon: Briefcase,
    items: [
      { to: '/leadership', label: 'nav.leadership' },
      { to: '/assets', label: 'nav.assets', permission: 'assets.read' },
    ],
  },
  {
    kind: 'group',
    id: 'reports',
    label: 'nav.group.reports',
    icon: ChartColumn,
    items: [
      {
        to: '/reports/monthly',
        label: 'nav.monthlyReport',
        permission: FINANCIAL_REPORTS,
        options: WHOLE_CHURCH,
      },
      {
        to: '/reports/income-expenditure',
        label: 'nav.incomeExpenditure',
        permission: FINANCIAL_REPORTS,
        options: WHOLE_CHURCH,
      },
      { to: '/reports/expenditure', label: 'nav.expenditure', permission: REGISTER_READERS },
      {
        to: '/reports/remittance',
        label: 'nav.remittanceStatement',
        permission: REMITTANCE_READERS,
        options: WHOLE_CHURCH,
      },
      {
        to: '/reports/giving',
        label: 'nav.givingStatement',
        permission: 'giving.read',
        options: WHOLE_CHURCH,
      },
      {
        to: '/reports/membership',
        label: 'nav.membershipReports',
        permission: 'members.read',
        options: WHOLE_CHURCH,
      },
      { to: '/reports/assets', label: 'nav.assetReports', permission: 'assets.read' },
    ],
  },
  {
    kind: 'group',
    id: 'financeSetup',
    label: 'nav.group.financeSetup',
    icon: SlidersHorizontal,
    items: [
      { to: '/periods', label: 'nav.periods', permission: PERIOD_READERS, options: WHOLE_CHURCH },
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
        options: WHOLE_CHURCH,
      },
    ],
  },
  {
    kind: 'group',
    id: 'admin',
    label: 'nav.group.admin',
    icon: Settings,
    items: [
      { to: '/settings/users', label: 'nav.users', permission: 'users.manage' },
      { to: '/settings/audit-log', label: 'nav.auditLog', permission: 'audit.read' },
      {
        to: '/settings/imports',
        label: 'nav.imports',
        permission: IMPORT_PERMISSION,
        alsoNeeds: IMPORT_ALSO_NEEDS,
        options: WHOLE_CHURCH,
      },
      { to: '/settings/church', label: 'nav.churchProfile', permission: 'settings.manage' },
      { to: '/settings/departments', label: 'nav.departments', permission: 'settings.manage' },
      { to: '/settings/positions', label: 'nav.positions', permission: 'leadership.manage' },
      {
        to: '/settings/asset-categories',
        label: 'nav.assetCategories',
        permission: 'assets.manage',
      },
    ],
  },
]

type Me = Schemas['MeOut']

function allowed(me: Me, item: NavItem): boolean {
  return (
    (!item.permission || can(me, item.permission, item.options)) &&
    (!item.alsoNeeds || can(me, item.alsoNeeds, item.options))
  )
}

/** The menu this user may see: links they lack are dropped, and so are emptied groups. */
export function visibleNav(me: Me): NavEntry[] {
  return NAV.flatMap((entry): NavEntry[] => {
    if (entry.kind === 'link') return allowed(me, entry) ? [entry] : []
    const items = entry.items.filter((item) => allowed(me, item))
    return items.length ? [{ ...entry, items }] : []
  })
}

/** Whether a link is the current page, matching how NavLink marks it active. */
export function isCurrent(to: string, pathname: string): boolean {
  if (to === '/') return pathname === '/'
  return pathname === to || pathname.startsWith(`${to}/`)
}
