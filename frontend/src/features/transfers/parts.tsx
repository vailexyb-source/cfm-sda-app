import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { useEnumLabel } from '../members/labels'
import { churchName, useChurches, useCreateChurch, type Church, type TransferStatus } from './api'

const TONES: Record<TransferStatus, string> = {
  REQUESTED: 'bg-sky-100 text-sky-800',
  BOARD_APPROVED: 'bg-indigo-100 text-indigo-800',
  LETTER_SENT: 'bg-amber-100 text-amber-900',
  COMPLETED: 'bg-green-100 text-green-800',
  REJECTED: 'bg-red-100 text-red-800',
  CANCELLED: 'bg-slate-200 text-slate-700',
}

export function TransferStatusPill({ status }: { status: TransferStatus }) {
  const label = useEnumLabel()
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONES[status]}`}>
      {label('transferStatus', status)}
    </span>
  )
}

/** BR-TRF-06: choose a church already on the list, or add one. */
export function ChurchPicker({
  label,
  value,
  onChange,
  error,
}: {
  label: string
  value: Church | null
  onChange: (church: Church | null) => void
  error?: string
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const churches = useChurches('')
  const create = useCreateChurch()
  const [adding, setAdding] = useState(false)
  const [form, setForm] = useState({ name: '', district: '', conference: '' })
  const [missing, setMissing] = useState(false)

  const add = async () => {
    if (!form.name.trim()) return setMissing(true)
    try {
      const made = await create.mutateAsync({
        name: form.name.trim(),
        district_name: form.district.trim() || null,
        conference_name: form.conference.trim() || null,
        address: null,
        phone: null,
        email: null,
      })
      onChange(made)
      setAdding(false)
    } catch {
      // shown below
    }
  }

  if (adding) {
    return (
      <fieldset className="space-y-3 rounded-md border border-slate-200 p-3">
        <legend className="px-1 text-sm font-medium text-slate-700">
          {t('transfers.newChurch')}
        </legend>
        <TextField
          label={t('transfers.churchName')}
          value={form.name}
          error={missing ? t('validation.required') : undefined}
          onChange={(e) => {
            setForm({ ...form, name: e.target.value })
            setMissing(false)
          }}
        />
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t('transfers.district')}
            value={form.district}
            onChange={(e) => setForm({ ...form, district: e.target.value })}
          />
          <TextField
            label={t('transfers.conference')}
            value={form.conference}
            onChange={(e) => setForm({ ...form, conference: e.target.value })}
          />
        </div>
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setAdding(false)}>
            {t('common.cancel')}
          </Button>
          <Button onClick={() => void add()} disabled={create.isPending}>
            {t('transfers.addChurch')}
          </Button>
        </div>
      </fieldset>
    )
  }
  return (
    <div>
      <Select
        label={label}
        placeholder={t('common.choose')}
        value={value ? String(value.id) : ''}
        error={error}
        options={(churches.data ?? []).map((c) => ({ value: String(c.id), label: churchName(c) }))}
        onChange={(e) =>
          onChange(churches.data?.find((c) => String(c.id) === e.target.value) ?? null)
        }
      />
      <Button variant="link" className="mt-1 text-xs" onClick={() => setAdding(true)}>
        {t('transfers.churchNotListed')}
      </Button>
    </div>
  )
}
