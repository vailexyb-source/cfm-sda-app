import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { ApiProblem, api, unwrap } from '../../api/client'
import { useAuth } from '../../auth/context'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { AuthLayout } from './AuthLayout'

/** Security §3. The server also rejects common passwords and ones containing the username. */
export const MIN_PASSWORD_LENGTH = 10
const MAX_PASSWORD_LENGTH = 128

type Field = 'current' | 'next' | 'confirm' | 'form'

/** Server error codes that belong to the new-password field. */
const NEW_PASSWORD_CODES = new Set([
  'PASSWORD_TOO_SHORT',
  'PASSWORD_TOO_LONG',
  'PASSWORD_TOO_COMMON',
  'PASSWORD_CONTAINS_USERNAME',
  'PASSWORD_UNCHANGED',
])

export function ChangePasswordPage() {
  const { t } = useTranslation()
  const { state, signIn } = useAuth()
  const navigate = useNavigate()
  const errorMessage = useErrorMessage()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({})
  const [busy, setBusy] = useState(false)

  const forced = state.status === 'signedIn' && state.purpose === 'password_change'

  function validate(): Partial<Record<Field, string>> {
    const found: Partial<Record<Field, string>> = {}
    if (next.length < MIN_PASSWORD_LENGTH) found.next = t('errors.PASSWORD_TOO_SHORT')
    else if (next.length > MAX_PASSWORD_LENGTH) found.next = t('errors.PASSWORD_TOO_LONG')
    if (confirm !== next) found.confirm = t('auth.passwordsDiffer')
    return found
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length > 0) return
    setBusy(true)
    try {
      const tokens = await unwrap(
        api.POST('/api/v1/auth/password/change', {
          body: { current_password: current, new_password: next },
        }),
      )
      await signIn(tokens)
      // Home; the guards send a session that still needs two-step setup on to that screen.
      navigate('/', { replace: true, state: forced ? null : { notice: 'passwordChanged' } })
    } catch (e) {
      const code = e instanceof ApiProblem ? e.code : ''
      const field: Field =
        code === 'CURRENT_PASSWORD_WRONG'
          ? 'current'
          : NEW_PASSWORD_CODES.has(code)
            ? 'next'
            : 'form'
      setErrors({ [field]: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title={t('auth.changePasswordTitle')}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {forced && <Alert tone="info">{t('auth.mustChangePassword')}</Alert>}
        {errors.form && <Alert tone="error">{errors.form}</Alert>}
        {/* Lets password managers attach the new password to the right account. */}
        {state.status === 'signedIn' && (
          <input
            type="text"
            name="username"
            autoComplete="username"
            value={state.me.username}
            readOnly
            hidden
          />
        )}
        <TextField
          label={t('auth.currentPassword')}
          type="password"
          name="current-password"
          autoComplete="current-password"
          required
          autoFocus
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          error={errors.current}
        />
        <TextField
          label={t('auth.newPassword')}
          hint={t('auth.passwordRules', { min: MIN_PASSWORD_LENGTH })}
          type="password"
          name="new-password"
          autoComplete="new-password"
          required
          value={next}
          onChange={(e) => setNext(e.target.value)}
          error={errors.next}
        />
        <TextField
          label={t('auth.confirmPassword')}
          type="password"
          name="confirm-password"
          autoComplete="new-password"
          required
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={errors.confirm}
        />
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={busy || !current || !next || !confirm}>
            {busy ? t('common.wait') : t('auth.changePassword')}
          </Button>
          {!forced && (
            <Button variant="secondary" onClick={() => navigate(-1)}>
              {t('common.cancel')}
            </Button>
          )}
        </div>
      </form>
    </AuthLayout>
  )
}
