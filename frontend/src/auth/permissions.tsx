import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { useCan } from './context'

/** Renders children only for users with the permission (or any of a list); otherwise a
 * short notice. */
export function RequirePermission({
  code,
  wholeChurch,
  children,
}: {
  code: string | readonly string[]
  wholeChurch?: boolean
  children: ReactNode
}) {
  const { t } = useTranslation()
  const allowed = useCan(code, { wholeChurch })
  if (!allowed) {
    return (
      <p role="alert" className="text-sm text-slate-600">
        {t('errors.FORBIDDEN')}
      </p>
    )
  }
  return <>{children}</>
}

/**
 * Member and household screens: members.read for the whole church (department-limited
 * grants wait for department membership, gap G20), plus members.write for the forms.
 */
export function MemberScreen({
  write = false,
  children,
}: {
  write?: boolean
  children: ReactNode
}) {
  return (
    <RequirePermission code="members.read" wholeChurch>
      {write ? <RequirePermission code="members.write">{children}</RequirePermission> : children}
    </RequirePermission>
  )
}
