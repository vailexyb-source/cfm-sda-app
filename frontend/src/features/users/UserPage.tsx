import { useCallback, useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useAuth } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDateTime } from '../../lib/format'
import type { MembershipStatus } from '../members/api'
import { MemberPicker, type ChosenMember } from '../members/MemberPicker'
import { MEMBER_STATUSES } from '../reports/lists'
import {
  isLocked,
  sameGrants,
  useSetRoles,
  useUpdateUser,
  useUser,
  useUserAction,
  type RoleGrant,
  type User,
  type UserAction,
} from './api'
import { RolesEditor } from './RolesEditor'
import { ConfirmDialog, TemporaryPasswordDialog, UserFlags } from './parts'

const ANY_STATUS = [...MEMBER_STATUSES] as MembershipStatus[]

export function UserPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const user = useUser(id)
  if (user.isError) return <Alert tone="error">{errorMessage(user.error)}</Alert>
  if (!user.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <Account user={user.data} />
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm">{children || '—'}</dd>
    </div>
  )
}

function Account({ user: u }: { user: User }) {
  const { t } = useTranslation()
  const { state } = useAuth()
  const self = state.status === 'signedIn' && state.me.id === u.id
  const [editing, setEditing] = useState(false)
  const close = useCallback(() => setEditing(false), [])

  return (
    <>
      <PageHeader
        title={u.full_name}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono">{u.username}</span>
            <UserFlags user={u} />
          </span>
        }
        actions={
          <>
            <Link to="/settings/users" className="text-brand-700 text-sm hover:underline">
              {t('users.all')}
            </Link>
            <Button variant="secondary" onClick={() => setEditing(true)}>
              {t('common.edit')}
            </Button>
          </>
        }
      />
      {editing && <EditDialog user={u} onClose={close} />}
      {self && (
        <div className="mb-4">
          <Alert tone="info">{t('users.self')}</Alert>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-3 font-semibold">{t('users.details')}</h2>
          <dl className="grid gap-4 sm:grid-cols-2">
            <Detail label={t('users.email')}>{u.email}</Detail>
            <Detail label={t('users.phone')}>{u.phone}</Detail>
            <Detail label={t('memberAccount.language')}>
              {u.preferred_language === 'en' ? 'English' : 'Kiswahili'}
            </Detail>
            <Detail label={t('users.member')}>
              {u.member_id && (
                <Link to={`/members/${u.member_id}`} className="text-brand-700 hover:underline">
                  {u.member_name ?? `#${u.member_id}`}
                </Link>
              )}
            </Detail>
            <Detail label={t('users.lastLogin')}>
              {u.last_login_at ? formatDateTime(u.last_login_at) : t('users.never')}
            </Detail>
            <Detail label={t('users.createdAt')}>{formatDateTime(u.created_at)}</Detail>
            {isLocked(u) && u.locked_until && (
              <Detail label={t('users.lockedUntil')}>{formatDateTime(u.locked_until)}</Detail>
            )}
          </dl>
        </section>
        <Security user={u} self={self} />
      </div>
      <Roles user={u} />
    </>
  )
}

function Roles({ user: u }: { user: User }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const save = useSetRoles(u.id)
  const saved: RoleGrant[] = u.roles.map((r) => ({
    role_code: r.role_code,
    department_id: r.department_id ?? null,
  }))
  const [grants, setGrants] = useState<RoleGrant[]>(saved)
  const changed = !sameGrants(grants, saved)

  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-1 font-semibold">{t('users.rolesTitle')}</h2>
      <p className="mb-3 text-sm text-slate-600">{t('users.rolesExplain')}</p>
      <RolesEditor value={grants} onChange={setGrants} />
      {save.isError && (
        <div className="mt-3">
          <Alert tone="error">{errorMessage(save.error)}</Alert>
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button onClick={() => save.mutate(grants)} disabled={!changed || save.isPending}>
          {save.isPending ? t('common.wait') : t('users.saveRoles')}
        </Button>
        {changed && <span className="text-sm text-amber-800">{t('receipts.unsaved')}</span>}
        {save.isSuccess && !changed && (
          <span className="text-sm text-green-800">{t('common.saved')}</span>
        )}
      </div>
    </section>
  )
}

type Pending = UserAction | 'deactivate' | 'reactivate'

function Security({ user: u, self }: { user: User; self: boolean }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const action = useUserAction(u.id)
  const update = useUpdateUser(u.id)
  const [pending, setPending] = useState<Pending | null>(null)
  const [password, setPassword] = useState<string | null>(null)
  const [done, setDone] = useState<Pending | null>(null)
  const close = useCallback(() => setPending(null), [])

  const run = async (what: Pending) => {
    try {
      if (what === 'deactivate' || what === 'reactivate') {
        await update.mutateAsync({ is_active: what === 'reactivate' })
      } else {
        const temporary = await action.mutateAsync(what)
        if (temporary) setPassword(temporary)
      }
      setDone(what)
    } catch {
      // shown below
    } finally {
      setPending(null)
    }
  }

  const error = action.error ?? update.error
  const busy = action.isPending || update.isPending
  const buttons: { what: Pending; show: boolean }[] = [
    { what: 'reset-password', show: !self && u.is_active },
    { what: 'reset-mfa', show: !self && u.mfa_enabled },
    { what: 'unlock', show: isLocked(u) },
    { what: 'force-logout', show: u.is_active },
    { what: 'deactivate', show: !self && u.is_active },
    { what: 'reactivate', show: !u.is_active },
  ]

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 font-semibold">{t('users.security')}</h2>
      <div className="flex flex-wrap gap-2">
        {buttons
          .filter((b) => b.show)
          .map((b) => (
            <Button key={b.what} variant="secondary" onClick={() => setPending(b.what)}>
              {t(`users.actions.${b.what}.button`)}
            </Button>
          ))}
      </div>
      {done && !error && (
        <p className="mt-3 text-sm text-green-800">{t(`users.actions.${done}.done`)}</p>
      )}
      {error && (
        <div className="mt-3">
          <Alert tone="error">{errorMessage(error)}</Alert>
        </div>
      )}
      {pending && (
        <ConfirmDialog
          title={t(`users.actions.${pending}.button`)}
          text={t(`users.actions.${pending}.confirm`, { name: u.full_name })}
          confirm={t(`users.actions.${pending}.button`)}
          busy={busy}
          onConfirm={() => void run(pending)}
          onClose={close}
        />
      )}
      {password && (
        <TemporaryPasswordDialog
          title={t('users.actions.reset-password.done')}
          username={u.username}
          password={password}
          onClose={() => setPassword(null)}
        />
      )}
    </section>
  )
}

function EditDialog({ user: u, onClose }: { user: User; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const update = useUpdateUser(u.id)
  const [fullName, setFullName] = useState(u.full_name)
  const [email, setEmail] = useState(u.email ?? '')
  const [phone, setPhone] = useState(u.phone ?? '')
  const [language, setLanguage] = useState(u.preferred_language)
  const [member, setMember] = useState<ChosenMember | null>(
    u.member_id ? { id: u.member_id, name: u.member_name ?? '', member_no: '' } : null,
  )

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    try {
      await update.mutateAsync({
        full_name: fullName.trim(),
        email: email.trim() || null,
        phone: phone.trim() || null,
        preferred_language: language,
        member_id: member?.id ?? null,
      })
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('users.edit')} onClose={onClose}>
      <form onSubmit={(e) => void submit(e)} className="space-y-3">
        <TextField
          label={t('users.fullName')}
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
        />
        <TextField
          label={t('users.email')}
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <TextField
          label={t('users.phone')}
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
        />
        <Select
          label={t('memberAccount.language')}
          value={language}
          options={[
            { value: 'sw', label: 'Kiswahili' },
            { value: 'en', label: 'English' },
          ]}
          onChange={(e) => setLanguage(e.target.value as 'sw' | 'en')}
        />
        <MemberPicker
          label={t('users.member')}
          hint={t('users.memberHint')}
          statuses={ANY_STATUS}
          value={member}
          onChange={setMember}
        />
        {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={update.isPending || !fullName.trim()}>
            {update.isPending ? t('common.wait') : t('common.save')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
