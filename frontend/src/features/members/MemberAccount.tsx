// A member's own sign-in (BRS §8.3 Q3): the administrator opens an account linked to the
// member with the MEMBER role, which shows them their own giving statement and nothing
// else; or adds MEMBER to an account already linked (a leader who also wants to see it).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { api, unwrap } from '../../api/client'
import { useCan } from '../../auth/context'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import type { Member } from './api'
import { suggestUsername } from './username'

const MEMBER_ROLE = 'MEMBER'

function useLinkedAccounts(memberId: number, enabled: boolean) {
  return useQuery({
    queryKey: ['users', 'member', memberId],
    queryFn: () => unwrap(api.GET('/api/v1/users', { params: { query: { member_id: memberId } } })),
    enabled,
  })
}

function useAccount(userId: number) {
  return useQuery({
    queryKey: ['user', userId],
    queryFn: () =>
      unwrap(api.GET('/api/v1/users/{user_id}', { params: { path: { user_id: userId } } })),
  })
}

/** On the member profile, for those who manage users. */
export function MemberAccount({ member }: { member: Member }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const canManage = useCan('users.manage')
  const accounts = useLinkedAccounts(member.id, canManage)
  const [opening, setOpening] = useState(false)
  const close = useCallback(() => setOpening(false), [])
  if (!canManage) return null

  return (
    <section className="mt-6 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-1 font-semibold">{t('memberAccount.title')}</h2>
      <p className="mb-3 text-sm text-slate-600">{t('memberAccount.explain')}</p>
      {accounts.isError && <Alert tone="error">{errorMessage(accounts.error)}</Alert>}
      {accounts.data?.items.length === 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-slate-500">{t('memberAccount.none')}</p>
          <Button variant="secondary" onClick={() => setOpening(true)}>
            {t('memberAccount.open')}
          </Button>
        </div>
      )}
      <ul className="space-y-2">
        {accounts.data?.items.map((u) => (
          <LinkedAccount key={u.id} userId={u.id} />
        ))}
      </ul>
      {opening && <OpenAccountDialog member={member} onClose={close} />}
    </section>
  )
}

function LinkedAccount({ userId }: { userId: number }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const queryClient = useQueryClient()
  const account = useAccount(userId)
  const allow = useMutation({
    mutationFn: (roles: { role_code: string; department_id: number | null }[]) =>
      unwrap(
        api.PUT('/api/v1/users/{user_id}/roles', {
          params: { path: { user_id: userId } },
          body: { roles },
        }),
      ),
    onSuccess: (detail) => queryClient.setQueryData(['user', userId], detail),
  })
  const u = account.data
  if (!u) return null
  const hasMember = u.roles.some((r) => r.role_code === MEMBER_ROLE)

  return (
    <li className="text-sm">
      <span className="flex flex-wrap items-center gap-3">
        <Link to={`/settings/users/${u.id}`} className="text-brand-700 font-mono hover:underline">
          {u.username}
        </Link>
        {!u.is_active && <span className="text-slate-500">({t('common.inactive')})</span>}
        <span className="text-slate-600">{u.roles.map((r) => r.role_code).join(', ')}</span>
        {hasMember ? (
          <span className="text-green-800">{t('memberAccount.seesGiving')}</span>
        ) : (
          <Button
            variant="secondary"
            disabled={allow.isPending}
            onClick={() =>
              allow.mutate([
                ...u.roles.map((r) => ({
                  role_code: r.role_code,
                  department_id: r.department_id ?? null,
                })),
                { role_code: MEMBER_ROLE, department_id: null },
              ])
            }
          >
            {t('memberAccount.allow')}
          </Button>
        )}
      </span>
      {allow.isError && <Alert tone="error">{errorMessage(allow.error)}</Alert>}
    </li>
  )
}

function OpenAccountDialog({ member, onClose }: { member: Member; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const queryClient = useQueryClient()
  const [username, setUsername] = useState(() => suggestUsername(member.full_name))
  const [language, setLanguage] = useState<'sw' | 'en'>('sw')
  const create = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/users', {
          body: {
            username: username.trim(),
            full_name: member.full_name,
            phone: member.phone ?? null,
            member_id: member.id,
            preferred_language: language,
            roles: [{ role_code: MEMBER_ROLE, department_id: null }],
          },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['users', 'member', member.id] }),
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    create.mutate()
  }

  if (create.data) {
    return (
      <Dialog title={t('memberAccount.opened')} onClose={onClose}>
        <p className="text-sm">
          {t('memberAccount.username')}:{' '}
          <span className="font-mono">{create.data.user.username}</span>
        </p>
        <p className="mt-2 text-sm">
          {t('memberAccount.temporaryPassword')}:{' '}
          <span className="font-mono text-base" data-testid="temporary-password">
            {create.data.temporary_password}
          </span>
        </p>
        <p className="mt-3 text-sm text-slate-600">{t('memberAccount.givePrivately')}</p>
        <div className="mt-4 flex justify-end">
          <Button onClick={onClose}>{t('common.close')}</Button>
        </div>
      </Dialog>
    )
  }

  return (
    <Dialog title={t('memberAccount.open')} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm text-slate-600">
          {t('memberAccount.forMember', { name: member.full_name })}
        </p>
        <TextField
          label={t('memberAccount.username')}
          hint={t('memberAccount.usernameHint')}
          value={username}
          autoComplete="off"
          onChange={(e) => setUsername(e.target.value)}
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
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending || username.trim().length < 3}>
            {create.isPending ? t('common.wait') : t('memberAccount.create')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
