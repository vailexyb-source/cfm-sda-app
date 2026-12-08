import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useErrorMessage } from '../../hooks/useErrorMessage'
import { Alert } from './Alert'
import { Button } from './Button'
import { Dialog } from './Dialog'
import { TextArea } from './TextArea'

/** A reason is asked for every step that sends work back or undoes it. */
export function ReasonDialog({
  title,
  intro,
  required,
  action,
  onConfirm,
  onClose,
}: {
  title: string
  intro?: string
  required: boolean
  action: string
  onConfirm: (text: string) => Promise<unknown>
  onClose: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const [text, setText] = useState('')
  const [missing, setMissing] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const confirm = async () => {
    if (required && !text.trim()) {
      setMissing(true)
      return
    }
    setBusy(true)
    setFailure(null)
    try {
      await onConfirm(text.trim())
      onClose()
    } catch (error) {
      setFailure(error)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog title={title} onClose={onClose}>
      <div className="space-y-4">
        {intro && <p className="text-sm text-slate-700">{intro}</p>}
        <TextArea
          label={required ? t('receipts.reason') : t('receipts.noteOptional')}
          value={text}
          maxLength={500}
          error={missing ? t('validation.required') : undefined}
          onChange={(e) => {
            setText(e.target.value)
            setMissing(false)
          }}
        />
        {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button onClick={() => void confirm()} disabled={busy}>
            {busy ? t('common.wait') : action}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
