import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'

import { RedirectIfSignedIn, RequireFullSession, RequireStep } from './auth/guards'
import { MemberScreen, RequirePermission } from './auth/permissions'
import { AppShell } from './components/layout/AppShell'
import { ChangePasswordPage } from './features/auth/ChangePasswordPage'
import { LoginPage } from './features/auth/LoginPage'
import { MfaSetupPage } from './features/auth/MfaSetupPage'
import { DashboardPage } from './features/dashboard/DashboardPage'
import {
  ChurchProfilePage,
  AuditLogPage,
  ImportsPage,
  ImportPage,
  UserPage,
  UsersPage,
  DepartmentsPage,
  HouseholdPage,
  HouseholdsPage,
  MemberFormPage,
  MemberProfilePage,
  MembersListPage,
  BankAccountsPage,
  OpeningBalancesPage,
  CategoriesPage,
  CategoryPage,
  FundAccountsPage,
  ProposalsPage,
  BatchesPage,
  BatchPage,
  CollectedVsBankedPage,
  DepositsPage,
  MonthlyReportPage,
  IncomeExpenditurePage,
  PeriodsPage,
  RequestPage,
  RequestsPage,
  VouchersPage,
  VoucherPage,
  ExpenditurePage,
  BudgetsPage,
  TermsPage,
  TransfersPage,
  TransferPage,
  BaptismsPage,
  MembershipReportsPage,
  NotificationsPage,
  AssetReportsPage,
  GivingStatementPage,
  MyGivingPage,
  BaptismPage,
  AssetsPage,
  AssetPage,
  DisposalsPage,
  AssetCategoriesPage,
  TermPage,
  PositionsPage,
  BudgetPage,
  RemittancesPage,
  BankBalancesPage,
  RemittanceStatementPage,
} from './lazyPages'
import { BANKING_READERS } from './features/banking/api'
import { BUDGET_READERS } from './features/budgets/api'
import { IMPORT_ALSO_NEEDS, IMPORT_PERMISSION } from './features/imports/api'
import { BAPTISM_READERS } from './features/baptisms/api'
import { TRANSFER_READERS } from './features/transfers/api'
import { RECEIPT_READERS } from './features/receipts/api'
import { FINANCIAL_REPORTS } from './features/reports/api'
import { PERIOD_READERS } from './features/periods/api'
import { REMITTANCE_READERS } from './features/remittances/api'
import { REQUEST_READERS } from './features/requests/api'
import { REGISTER_READERS, VOUCHER_READERS } from './features/vouchers/api'

// The treasurer proposes split changes; the pastor reviews them (Security §4.2).
const FINANCE_REVIEW = ['finance.config', 'finance.config_approve']

export const routes: RouteObject[] = [
  {
    element: <RedirectIfSignedIn />,
    children: [{ path: '/login', element: <LoginPage /> }],
  },
  {
    element: <RequireStep step="/password" />,
    children: [{ path: '/password', element: <ChangePasswordPage /> }],
  },
  {
    element: <RequireStep step="/mfa-setup" />,
    children: [{ path: '/mfa-setup', element: <MfaSetupPage /> }],
  },
  {
    element: <RequireFullSession />,
    children: [
      {
        path: '/',
        element: <AppShell />,
        children: [
          { index: true, element: <DashboardPage /> },
          {
            path: 'members',
            element: (
              <MemberScreen>
                <MembersListPage />
              </MemberScreen>
            ),
          },
          {
            path: 'members/new',
            element: (
              <MemberScreen write>
                <MemberFormPage />
              </MemberScreen>
            ),
          },
          {
            path: 'members/:id',
            element: (
              <MemberScreen>
                <MemberProfilePage />
              </MemberScreen>
            ),
          },
          {
            path: 'members/:id/edit',
            element: (
              <MemberScreen write>
                <MemberFormPage />
              </MemberScreen>
            ),
          },
          {
            path: 'transfers',
            element: (
              <RequirePermission code={TRANSFER_READERS} wholeChurch>
                <TransfersPage />
              </RequirePermission>
            ),
          },
          {
            path: 'transfers/:id',
            element: (
              <RequirePermission code={TRANSFER_READERS} wholeChurch>
                <TransferPage />
              </RequirePermission>
            ),
          },
          {
            path: 'baptisms',
            element: (
              <RequirePermission code={BAPTISM_READERS} wholeChurch>
                <BaptismsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'baptisms/:id',
            element: (
              <RequirePermission code={BAPTISM_READERS} wholeChurch>
                <BaptismPage />
              </RequirePermission>
            ),
          },
          {
            path: 'households',
            element: (
              <MemberScreen>
                <HouseholdsPage />
              </MemberScreen>
            ),
          },
          {
            path: 'households/:id',
            element: (
              <MemberScreen>
                <HouseholdPage />
              </MemberScreen>
            ),
          },
          {
            path: 'receipts',
            element: (
              <RequirePermission code={RECEIPT_READERS}>
                <BatchesPage />
              </RequirePermission>
            ),
          },
          {
            path: 'receipts/:id',
            element: (
              <RequirePermission code={RECEIPT_READERS}>
                <BatchPage />
              </RequirePermission>
            ),
          },
          {
            path: 'deposits',
            element: (
              <RequirePermission code={BANKING_READERS}>
                <DepositsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'banking',
            element: (
              <RequirePermission code={BANKING_READERS}>
                <CollectedVsBankedPage />
              </RequirePermission>
            ),
          },
          {
            path: 'reports/monthly',
            element: (
              <RequirePermission code={FINANCIAL_REPORTS} wholeChurch>
                <MonthlyReportPage />
              </RequirePermission>
            ),
          },
          { path: 'notifications', element: <NotificationsPage /> },
          {
            path: 'reports/membership',
            element: (
              <RequirePermission code="members.read" wholeChurch>
                <MembershipReportsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'my-giving',
            element: (
              <RequirePermission code="giving.own">
                <MyGivingPage />
              </RequirePermission>
            ),
          },
          {
            path: 'reports/giving',
            element: (
              <RequirePermission code="giving.read" wholeChurch>
                <GivingStatementPage />
              </RequirePermission>
            ),
          },
          {
            path: 'reports/assets',
            element: (
              <RequirePermission code="assets.read">
                <AssetReportsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'reports/income-expenditure',
            element: (
              <RequirePermission code={FINANCIAL_REPORTS} wholeChurch>
                <IncomeExpenditurePage />
              </RequirePermission>
            ),
          },
          {
            path: 'fund-requests',
            element: (
              <RequirePermission code={REQUEST_READERS}>
                <RequestsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'fund-requests/:id',
            element: (
              <RequirePermission code={REQUEST_READERS}>
                <RequestPage />
              </RequirePermission>
            ),
          },
          {
            path: 'vouchers',
            element: (
              <RequirePermission code={VOUCHER_READERS}>
                <VouchersPage />
              </RequirePermission>
            ),
          },
          {
            path: 'vouchers/:id',
            element: (
              <RequirePermission code={VOUCHER_READERS}>
                <VoucherPage />
              </RequirePermission>
            ),
          },
          {
            path: 'reports/expenditure',
            element: (
              <RequirePermission code={REGISTER_READERS}>
                <ExpenditurePage />
              </RequirePermission>
            ),
          },
          {
            path: 'remittances',
            element: (
              <RequirePermission code={REMITTANCE_READERS} wholeChurch>
                <RemittancesPage />
              </RequirePermission>
            ),
          },
          {
            path: 'bank-balances',
            element: (
              <RequirePermission code={REMITTANCE_READERS} wholeChurch>
                <BankBalancesPage />
              </RequirePermission>
            ),
          },
          {
            path: 'reports/remittance',
            element: (
              <RequirePermission code={REMITTANCE_READERS} wholeChurch>
                <RemittanceStatementPage />
              </RequirePermission>
            ),
          },
          {
            path: 'budgets',
            element: (
              <RequirePermission code={BUDGET_READERS}>
                <BudgetsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'budgets/:id',
            element: (
              <RequirePermission code={BUDGET_READERS}>
                <BudgetPage />
              </RequirePermission>
            ),
          },
          { path: 'leadership', element: <TermsPage /> },
          { path: 'leadership/:id', element: <TermPage /> },
          {
            path: 'assets',
            element: (
              <RequirePermission code="assets.read">
                <AssetsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'assets/:id',
            element: (
              <RequirePermission code="assets.read">
                <AssetPage />
              </RequirePermission>
            ),
          },
          {
            path: 'asset-disposals',
            element: (
              <RequirePermission code="assets.read">
                <DisposalsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'settings/asset-categories',
            element: (
              <RequirePermission code="assets.manage">
                <AssetCategoriesPage />
              </RequirePermission>
            ),
          },
          {
            path: 'settings/positions',
            element: (
              <RequirePermission code="leadership.manage">
                <PositionsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'periods',
            element: (
              <RequirePermission code={PERIOD_READERS} wholeChurch>
                <PeriodsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'settings/imports',
            element: (
              <RequirePermission code={IMPORT_PERMISSION} wholeChurch>
                <RequirePermission code={IMPORT_ALSO_NEEDS} wholeChurch>
                  <ImportsPage />
                </RequirePermission>
              </RequirePermission>
            ),
          },
          {
            path: 'settings/imports/:id',
            element: (
              <RequirePermission code={IMPORT_PERMISSION} wholeChurch>
                <RequirePermission code={IMPORT_ALSO_NEEDS} wholeChurch>
                  <ImportPage />
                </RequirePermission>
              </RequirePermission>
            ),
          },
          {
            path: 'settings/audit-log',
            element: (
              <RequirePermission code="audit.read">
                <AuditLogPage />
              </RequirePermission>
            ),
          },
          {
            path: 'settings/users',
            element: (
              <RequirePermission code="users.manage">
                <UsersPage />
              </RequirePermission>
            ),
          },
          {
            path: 'settings/users/:id',
            element: (
              <RequirePermission code="users.manage">
                <UserPage />
              </RequirePermission>
            ),
          },
          {
            path: 'settings/church',
            element: (
              <RequirePermission code="settings.manage">
                <ChurchProfilePage />
              </RequirePermission>
            ),
          },
          {
            path: 'finance/categories',
            element: (
              <RequirePermission code="finance.config">
                <CategoriesPage />
              </RequirePermission>
            ),
          },
          {
            path: 'finance/categories/:id',
            element: (
              <RequirePermission code={FINANCE_REVIEW}>
                <CategoryPage />
              </RequirePermission>
            ),
          },
          {
            path: 'finance/funds',
            element: (
              <RequirePermission code="finance.config">
                <FundAccountsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'finance/proposals',
            element: (
              <RequirePermission code={FINANCE_REVIEW}>
                <ProposalsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'finance/bank-accounts',
            element: (
              <RequirePermission code={['finance.config', 'banking.manage']}>
                <BankAccountsPage />
              </RequirePermission>
            ),
          },
          {
            path: 'finance/opening-balances',
            element: (
              <RequirePermission code={['finance.config', 'reports.financial']} wholeChurch>
                <OpeningBalancesPage />
              </RequirePermission>
            ),
          },
          {
            path: 'settings/departments',
            element: (
              <RequirePermission code="settings.manage">
                <DepartmentsPage />
              </RequirePermission>
            ),
          },
        ],
      },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
]

export const router = createBrowserRouter(routes)
