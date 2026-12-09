import QRCode from 'qrcode'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { api, unwrap, type Schemas } from '../../api/client'
import { useAuth } from '../../auth/context'
import { setSession } from '../../auth/session'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { AuthLayout } from './AuthLayout'

type Setup = Schemas['MfaSetupResponse'] & { qr: string }

/** "JBSWY3DPEHPK3PXP" → "JBSW Y3DP EHPK 3PXP", easier to type into an app by hand. */
function groupSecret(secret: string): string {
  return secret.replace(/(.{4})(?=.)/g, '$1 ')
}

/**
 * Security §3: scan the QR code (or type the key), confirm with one code, then save the
 * ten one-time recovery codes, which are shown only here.
 */
export function MfaSetupPage() {
  const { t } = useTranslation()
  const { state, reload } = useAuth()
  const errorMessage = useErrorMessage()
  const [setup, setSetup] = useState<Setup | null>(null)
  const [otp, setOtp] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [saved, setSaved] = useState(false)
  const [copied, setCopied] = useState(false)

  // Each call makes a new secret, so start once per visit (StrictMode runs effects twice).
  const started = useRef(false)
  const [startError, setStartError] = useState<string | null>(null)
  const start = useCallback(async () => {
    setStartError(null)
    try {
      const result = await unwrap(api.POST('/api/v1/auth/mfa/setup'))
      // SVG as a data: URL: no canvas, and no raw HTML injected into the page.
      const svg = await QRCode.toString(result.otpauth_uri, { type: 'svg', margin: 1 })
      setSetup({ ...result, qr: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}` })
    } catch (e) {
      setStartError(errorMessage(e))
    }
  }, [errorMessage])
  useEffect(() => {
    if (started.current) return
    started.current = true
    void start()
  }, [start]) // runs once (the ref): restarting would replace the secret being scanned

  async function verify(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const result = await unwrap(
        api.POST('/api/v1/auth/mfa/verify', { body: { otp: otp.replace(/\s/g, '') } }),
      )
      // Keep the new session now (the old one was ended), but stay on this screen until
      // the user has saved the recovery codes: reload() at "Continue" moves on.
      setSession(result)
      setCodes(result.recovery_codes)
    } catch (e) {
      setError(errorMessage(e))
      setOtp('')
    } finally {
      setBusy(false)
    }
  }

  async function copyCodes() {
    if (!codes) return
    try {
      await navigator.clipboard.writeText(codes.join('\n'))
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }

  const forced = state.status === 'signedIn' && state.purpose === 'mfa_setup'

  if (codes) {
    return (
      <AuthLayout title={t('mfa.codesTitle')}>
        <div className="space-y-4">
          <Alert tone="success">{t('mfa.enabled')}</Alert>
          <p className="text-sm text-slate-700">{t('mfa.codesExplain')}</p>
          <ol
            aria-label={t('mfa.codesTitle')}
            className="grid grid-cols-2 gap-2 rounded-md bg-slate-100 p-3 font-mono text-sm"
          >
            {codes.map((code) => (
              <li key={code}>{code}</li>
            ))}
          </ol>
          <div className="flex gap-3">
            <Button variant="secondary" onClick={() => void copyCodes()}>
              {copied ? t('mfa.copied') : t('mfa.copy')}
            </Button>
            <Button variant="secondary" onClick={() => window.print()}>
              {t('mfa.print')}
            </Button>
          </div>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={saved}
              onChange={(e) => setSaved(e.target.checked)}
            />
            {t('mfa.savedConfirm')}
          </label>
          <Button className="w-full" disabled={!saved} onClick={() => void reload()}>
            {t('common.continue')}
          </Button>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title={t('mfa.title')}>
      <div className="space-y-4">
        {forced && <Alert tone="info">{t('mfa.required')}</Alert>}
        {startError && (
          <Alert tone="error">
            {startError}{' '}
            <Button variant="link" onClick={() => void start()}>
              {t('common.retry')}
            </Button>
          </Alert>
        )}
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>{t('mfa.step1')}</li>
          <li>{t('mfa.step2')}</li>
          <li>{t('mfa.step3')}</li>
        </ol>
        {setup ? (
          <div className="flex flex-col items-center gap-2">
            <img src={setup.qr} alt={t('mfa.qrAlt')} className="h-48 w-48" />
            <p className="text-xs text-slate-500">{t('mfa.manualKey')}</p>
            <code
              className="rounded bg-slate-100 px-2 py-1 font-mono text-sm"
              translate="no"
              data-testid="mfa-secret"
            >
              {groupSecret(setup.secret)}
            </code>
          </div>
        ) : (
          !startError && <p className="text-sm text-slate-500">{t('common.loading')}</p>
        )}
        <form onSubmit={verify} className="space-y-4" noValidate>
          {error && <Alert tone="error">{error}</Alert>}
          <TextField
            label={t('mfa.codeLabel')}
            name="otp"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={10}
            required
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
          />
          <Button
            type="submit"
            className="w-full"
            disabled={busy || !setup || otp.replace(/\s/g, '').length < 6}
          >
            {busy ? t('common.wait') : t('mfa.confirm')}
          </Button>
        </form>
      </div>
    </AuthLayout>
  )
}
