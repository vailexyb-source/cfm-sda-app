import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiProblem, api, unwrap } from '../../api/client'
import { useAuth } from '../../auth/context'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { AuthLayout } from './AuthLayout'

/**
 * Two steps on one screen: username and password, then (for accounts with two-step
 * verification) the code from the authenticator app or a recovery code. The API asks for
 * the code with MFA_REQUIRED only after the password was right.
 */
export function LoginPage() {
  const { t } = useTranslation()
  const { state, signIn } = useAuth()
  const errorMessage = useErrorMessage()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [needsCode, setNeedsCode] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const reason = state.status === 'signedOut' ? state.reason : undefined

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const tokens = await unwrap(
        api.POST('/api/v1/auth/login', {
          body: { username: username.trim(), password, otp: needsCode ? otp.trim() : null },
        }),
      )
      await signIn(tokens)
    } catch (e) {
      const code = e instanceof ApiProblem ? e.code : null
      if (code === 'MFA_REQUIRED') {
        setNeedsCode(true)
      } else {
        if (code === 'INVALID_CREDENTIALS') {
          // Start again from the password: the account may have been locked meanwhile.
          setNeedsCode(false)
          setPassword('')
        }
        setOtp('')
        setError(errorMessage(e))
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title={t('auth.signInTitle')}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {reason && !error && (
          <Alert tone="warning">
            {t(reason === 'idle' ? 'auth.signedOutIdle' : 'auth.signedOutExpired')}
          </Alert>
        )}
        {error && <Alert tone="error">{error}</Alert>}
        {!needsCode ? (
          <>
            <TextField
              label={t('auth.username')}
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <TextField
              label={t('auth.password')}
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </>
        ) : (
          <>
            <p className="text-sm text-slate-600">{t('auth.codePrompt')}</p>
            <TextField
              label={t('auth.code')}
              hint={t('auth.codeHint')}
              name="otp"
              autoComplete="one-time-code"
              autoCapitalize="none"
              spellCheck={false}
              required
              autoFocus
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
            />
          </>
        )}
        <Button
          type="submit"
          className="w-full"
          disabled={busy || !username.trim() || !password || (needsCode && !otp.trim())}
        >
          {busy ? t('common.wait') : t(needsCode ? 'auth.verify' : 'auth.signIn')}
        </Button>
        {needsCode && (
          <Button
            variant="link"
            onClick={() => {
              setNeedsCode(false)
              setOtp('')
              setPassword('')
              setError(null)
            }}
          >
            {t('auth.back')}
          </Button>
        )}
      </form>
    </AuthLayout>
  )
}
