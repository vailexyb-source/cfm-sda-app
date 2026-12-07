import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'

import { RedirectIfSignedIn, RequireFullSession, RequireStep } from './auth/guards'
import { AppShell } from './components/layout/AppShell'
import { ChangePasswordPage } from './features/auth/ChangePasswordPage'
import { LoginPage } from './features/auth/LoginPage'
import { MfaSetupPage } from './features/auth/MfaSetupPage'
import { DashboardPage } from './features/dashboard/DashboardPage'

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
        children: [{ index: true, element: <DashboardPage /> }],
      },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
]

export const router = createBrowserRouter(routes)
