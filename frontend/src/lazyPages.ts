import { lazy } from 'react'

// Screens past sign-in load on first visit: the sign-in page stays small on slow links.
export const HouseholdPage = lazy(() =>
  import('./features/households/HouseholdPage').then((m) => ({ default: m.HouseholdPage })),
)
export const HouseholdsPage = lazy(() =>
  import('./features/households/HouseholdsPage').then((m) => ({ default: m.HouseholdsPage })),
)
export const MemberFormPage = lazy(() =>
  import('./features/members/MemberFormPage').then((m) => ({ default: m.MemberFormPage })),
)
export const MemberProfilePage = lazy(() =>
  import('./features/members/MemberProfilePage').then((m) => ({ default: m.MemberProfilePage })),
)
export const MembersListPage = lazy(() =>
  import('./features/members/MembersListPage').then((m) => ({ default: m.MembersListPage })),
)
export const AuditLogPage = lazy(() =>
  import('./features/audit/AuditLogPage').then((m) => ({ default: m.AuditLogPage })),
)
export const ImportsPage = lazy(() =>
  import('./features/imports/ImportsPage').then((m) => ({ default: m.ImportsPage })),
)
export const ImportPage = lazy(() =>
  import('./features/imports/ImportPage').then((m) => ({ default: m.ImportPage })),
)
export const UsersPage = lazy(() =>
  import('./features/users/UsersPage').then((m) => ({ default: m.UsersPage })),
)
export const UserPage = lazy(() =>
  import('./features/users/UserPage').then((m) => ({ default: m.UserPage })),
)
export const ChurchProfilePage = lazy(() =>
  import('./features/settings/ChurchProfilePage').then((m) => ({ default: m.ChurchProfilePage })),
)
export const DepartmentsPage = lazy(() =>
  import('./features/settings/DepartmentsPage').then((m) => ({ default: m.DepartmentsPage })),
)
export const OpeningBalancesPage = lazy(() =>
  import('./features/finance/OpeningBalancesPage').then((m) => ({
    default: m.OpeningBalancesPage,
  })),
)
export const BankAccountsPage = lazy(() =>
  import('./features/finance/BankAccountsPage').then((m) => ({ default: m.BankAccountsPage })),
)
export const CategoriesPage = lazy(() =>
  import('./features/finance/CategoriesPage').then((m) => ({ default: m.CategoriesPage })),
)
export const CategoryPage = lazy(() =>
  import('./features/finance/CategoryPage').then((m) => ({ default: m.CategoryPage })),
)
export const FundAccountsPage = lazy(() =>
  import('./features/finance/FundAccountsPage').then((m) => ({ default: m.FundAccountsPage })),
)
export const ProposalsPage = lazy(() =>
  import('./features/finance/ProposalsPage').then((m) => ({ default: m.ProposalsPage })),
)
export const BatchesPage = lazy(() =>
  import('./features/receipts/BatchesPage').then((m) => ({ default: m.BatchesPage })),
)
export const DepositsPage = lazy(() =>
  import('./features/banking/DepositsPage').then((m) => ({ default: m.DepositsPage })),
)
export const CollectedVsBankedPage = lazy(() =>
  import('./features/banking/CollectedVsBankedPage').then((m) => ({
    default: m.CollectedVsBankedPage,
  })),
)
export const BatchPage = lazy(() =>
  import('./features/receipts/BatchPage').then((m) => ({ default: m.BatchPage })),
)
export const MonthlyReportPage = lazy(() =>
  import('./features/reports/MonthlyReportPage').then((m) => ({ default: m.MonthlyReportPage })),
)
export const IncomeExpenditurePage = lazy(() =>
  import('./features/reports/IncomeExpenditurePage').then((m) => ({
    default: m.IncomeExpenditurePage,
  })),
)
export const PeriodsPage = lazy(() =>
  import('./features/periods/PeriodsPage').then((m) => ({ default: m.PeriodsPage })),
)
export const RequestsPage = lazy(() =>
  import('./features/requests/RequestsPage').then((m) => ({ default: m.RequestsPage })),
)
export const RequestPage = lazy(() =>
  import('./features/requests/RequestPage').then((m) => ({ default: m.RequestPage })),
)
export const VouchersPage = lazy(() =>
  import('./features/vouchers/VouchersPage').then((m) => ({ default: m.VouchersPage })),
)
export const VoucherPage = lazy(() =>
  import('./features/vouchers/VoucherPage').then((m) => ({ default: m.VoucherPage })),
)
export const ExpenditurePage = lazy(() =>
  import('./features/vouchers/ExpenditurePage').then((m) => ({ default: m.ExpenditurePage })),
)
export const RemittancesPage = lazy(() =>
  import('./features/remittances/RemittancesPage').then((m) => ({ default: m.RemittancesPage })),
)
export const BankBalancesPage = lazy(() =>
  import('./features/remittances/BankBalancesPage').then((m) => ({ default: m.BankBalancesPage })),
)
export const RemittanceStatementPage = lazy(() =>
  import('./features/remittances/RemittanceStatementPage').then((m) => ({
    default: m.RemittanceStatementPage,
  })),
)
export const BudgetsPage = lazy(() =>
  import('./features/budgets/BudgetsPage').then((m) => ({ default: m.BudgetsPage })),
)
export const BudgetPage = lazy(() =>
  import('./features/budgets/BudgetPage').then((m) => ({ default: m.BudgetPage })),
)
export const TermsPage = lazy(() =>
  import('./features/leadership/TermsPage').then((m) => ({ default: m.TermsPage })),
)
export const TermPage = lazy(() =>
  import('./features/leadership/TermPage').then((m) => ({ default: m.TermPage })),
)
export const PositionsPage = lazy(() =>
  import('./features/leadership/PositionsPage').then((m) => ({ default: m.PositionsPage })),
)
export const TransfersPage = lazy(() =>
  import('./features/transfers/TransfersPage').then((m) => ({ default: m.TransfersPage })),
)
export const TransferPage = lazy(() =>
  import('./features/transfers/TransferPage').then((m) => ({ default: m.TransferPage })),
)
export const AssetsPage = lazy(() =>
  import('./features/assets/AssetsPage').then((m) => ({ default: m.AssetsPage })),
)
export const AssetPage = lazy(() =>
  import('./features/assets/AssetPage').then((m) => ({ default: m.AssetPage })),
)
export const DisposalsPage = lazy(() =>
  import('./features/assets/DisposalsPage').then((m) => ({ default: m.DisposalsPage })),
)
export const AssetCategoriesPage = lazy(() =>
  import('./features/assets/CategoriesPage').then((m) => ({ default: m.CategoriesPage })),
)
export const NotificationsPage = lazy(() =>
  import('./features/notifications/NotificationsPage').then((m) => ({
    default: m.NotificationsPage,
  })),
)
export const MembershipReportsPage = lazy(() =>
  import('./features/reports/ListReportsPages').then((m) => ({
    default: m.MembershipReportsPage,
  })),
)
export const AssetReportsPage = lazy(() =>
  import('./features/reports/ListReportsPages').then((m) => ({ default: m.AssetReportsPage })),
)
export const MyGivingPage = lazy(() =>
  import('./features/reports/ListReportsPages').then((m) => ({ default: m.MyGivingPage })),
)
export const GivingStatementPage = lazy(() =>
  import('./features/reports/ListReportsPages').then((m) => ({ default: m.GivingStatementPage })),
)
export const BaptismsPage = lazy(() =>
  import('./features/baptisms/BaptismsPage').then((m) => ({ default: m.BaptismsPage })),
)
export const BaptismPage = lazy(() =>
  import('./features/baptisms/BaptismPage').then((m) => ({ default: m.BaptismPage })),
)
