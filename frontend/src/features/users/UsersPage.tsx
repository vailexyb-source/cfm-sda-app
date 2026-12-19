import { useCallback, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Pagination } from '../../components/ui/Pagination'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDateTime } from '../../lib/format'
import type { MembershipStatus } from '../members/api'
import { MemberPicker, type ChosenMember } from '../members/MemberPicker'
import { MEMBER_STATUSES } from '../reports/lists'
import {
  PAGE_SIZE,
  useCreateUser,
  useGrantText,
  useRoles,
  useUsers,
  type RoleGrant,
  type User,
  type UserQuery,
} from './api'
import { RolesEditor } from './RolesEditor'
import { TemporaryPasswordDialog, UserFlags } from './parts'

type Status = 'active' | 'inactive' | 'all'

/** Watumiaji: every account, with its roles and linked member (G39). */
export function UsersPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const [text, setText] = useState('')
  const [role, setRole] = useState('')
  const [status, setStatus] = useState<Status>('active')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const close = useCallback(() => setCreating(false), [])
  const roles = useRoles()
  const grantText = useGrantText()
  const query: UserQuery = {
    q: text.trim() || undefined,
    role: role || undefined,
    active: status === 'all' ? undefined : status === 'active',
    page,
  }
  const users = useUsers(query)

  return (
    <>
      <PageHeader
        title={t('users.title')}
        subtitle={t('users.explain')}
        actions={<Button onClick={() => setCreating(true)}>{t('users.new')}</Button>}
      />
      {creating && <NewUserDialog onClose={close} />}
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-64">
          <TextField
            label={t('users.search')}
            value={text}
            onChange={(e) => {
              setText(e.target.value)
              setPage(1)
            }}
          />
        </div>
        <div className="w-64">
          <Select
            label={t('users.role')}
            placeholder={t('users.anyRole')}
            value={role}
            options={(roles.data ?? []).map((r) => ({ value: r.code, label: r.name }))}
            onChange={(e) => {
              setRole(e.target.value)
              setPage(1)
            }}
          />
        </div>
        <div className="w-44">
          <Select
            label={t('users.status')}
            value={status}
            options={(['active', 'inactive', 'all'] as const).map((value) => ({
              value,
              label: t(`users.statuses.${value}`),
            }))}
            onChange={(e) => {
              setStatus(e.target.value as Status)
              setPage(1)
            }}
          />
        </div>
      </div>
      {users.isError && <Alert tone="error">{errorMessage(users.error)}</Alert>}
      {users.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {users.data && (
        <>
          <div className="mb-3 overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-100 text-left text-slate-700">
                <tr>
                  <th className="px-3 py-2">{t('users.name')}</th>
                  <th className="px-3 py-2">{t('users.username')}</th>
                  <th className="px-3 py-2">{t('users.roles')}</th>
                  <th className="px-3 py-2">{t('users.member')}</th>
                  <th className="px-3 py-2">{t('users.status')}</th>
                  <th className="px-3 py-2">{t('users.lastLogin')}</th>
                </tr>
              </thead>
              <tbody>
                {users.data.items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-3 py-3 text-slate-500">
                      {t('users.none')}
                    </td>
                  </tr>
                )}
                {users.data.items.map((u) => (
                  <tr key={u.id} className="border-t border-slate-100 align-top">
                    <td className="px-3 py-2">
                      <Link
                        to={`/settings/users/${u.id}`}
                        className="text-brand-700 hover:underline"
                      >
                        {u.full_name}
                      </Link>
                    </td>
                    <td className="px-3 py-2 font-mono">{u.username}</td>
                    <td className="px-3 py-2">{u.roles.map(grantText).join(', ') || '—'}</td>
                    <td className="px-3 py-2">{u.member_name ?? '—'}</td>
                    <td className="px-3 py-2">
                      <UserFlags user={u} />
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {u.last_login_at ? formatDateTime(u.last_login_at) : t('users.never')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pageSize={PAGE_SIZE} total={users.data.total} onPage={setPage} />
        </>
      )}
    </>
  )
}

const ANY_STATUS = [...MEMBER_STATUSES] as MembershipStatus[]

function NewUserDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const create = useCreateUser()
  const [username, setUsername] = useState('')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [language, setLanguage] = useState<'sw' | 'en'>('sw')
  const [member, setMember] = useState<ChosenMember | null>(null)
  const [roles, setRoles] = useState<RoleGrant[]>([])
  const [created, setCreated] = useState<{ user: User; password: string } | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    try {
      const out = await create.mutateAsync({
        username: username.trim(),
        full_name: fullName.trim(),
        email: email.trim() || null,
        phone: phone.trim() || null,
        member_id: member?.id ?? null,
        preferred_language: language,
        roles,
      })
      setCreated({ user: out.user, password: out.temporary_password })
    } catch {
      // shown below from create.error
    }
  }

  if (created) {
    return (
      <TemporaryPasswordDialog
        title={t('users.created')}
        username={created.user.username}
        password={created.password}
        onClose={() => {
          onClose()
          void navigate(`/settings/users/${created.user.id}`)
        }}
      />
    )
  }

  return (
    <Dialog title={t('users.new')} onClose={onClose}>
      <form onSubmit={(e) => void submit(e)} className="space-y-3">
        <TextField
          label={t('users.fullName')}
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
        />
        <TextField
          label={t('users.username')}
          hint={t('memberAccount.usernameHint')}
          autoComplete="off"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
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
        <RolesEditor value={roles} onChange={setRoles} />
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button
            type="submit"
            disabled={create.isPending || username.trim().length < 3 || !fullName.trim()}
          >
            {create.isPending ? t('common.wait') : t('users.create')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
