import { useTranslation } from 'react-i18next'

import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { isLocked, type User } from './api'

/** Inactive, locked, must change the password, two-step on: at a glance. */
export function UserFlags({ user }: { user: User }) {
  const { t } = useTranslation()
  const flags: [string, string][] = []
  if (!user.is_active) flags.push([t('users.flags.inactive'), 'bg-slate-200 text-slate-700'])
  if (isLocked(user)) flags.push([t('users.flags.locked'), 'bg-red-50 text-red-700'])
  if (user.must_change_password)
    flags.push([t('users.flags.mustChange'), 'bg-amber-50 text-amber-800'])
  if (user.mfa_enabled) flags.push([t('users.flags.mfa'), 'bg-green-50 text-green-800'])
  if (user.is_active && flags.length === 0)
    flags.push([t('users.flags.active'), 'bg-green-50 text-green-800'])
  return (
    <span className="flex flex-wrap gap-1">
      {flags.map(([text, tone]) => (
        <span key={text} className={`rounded px-1.5 py-0.5 text-xs whitespace-nowrap ${tone}`}>
          {text}
        </span>
      ))}
    </span>
  )
}

/** The temporary password, once: the administrator gives it to the person privately. */
export function TemporaryPasswordDialog({
  title,
  username,
  password,
  onClose,
}: {
  title: string
  username: string
  password: string
  onClose: () => void
}) {
  const { t } = useTranslation()
  return (
    <Dialog title={title} onClose={onClose}>
      <p className="text-sm">
        {t('memberAccount.username')}: <span className="font-mono">{username}</span>
      </p>
      <p className="mt-2 text-sm">
        {t('memberAccount.temporaryPassword')}:{' '}
        <span className="font-mono text-base" data-testid="temporary-password">
          {password}
        </span>
      </p>
      <p className="mt-3 text-sm text-slate-600">{t('users.givePrivately')}</p>
      <div className="mt-4 flex justify-end">
        <Button onClick={onClose}>{t('common.close')}</Button>
      </div>
    </Dialog>
  )
}

/** "Are you sure?" for actions that sign someone out or take away access. */
export function ConfirmDialog({
  title,
  text,
  confirm,
  busy,
  onConfirm,
  onClose,
  children,
}: {
  title: string
  text: string
  confirm: string
  busy: boolean
  onConfirm: () => void
  onClose: () => void
  children?: React.ReactNode
}) {
  const { t } = useTranslation()
  return (
    <Dialog title={title} onClose={onClose}>
      <p className="text-sm">{text}</p>
      {children}
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button onClick={onConfirm} disabled={busy}>
          {busy ? t('common.wait') : confirm}
        </Button>
      </div>
    </Dialog>
  )
}
