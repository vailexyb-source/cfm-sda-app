import { useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { api, unwrap } from '../../api/client'
import { useAuth } from '../../auth/context'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { todayIso } from '../../lib/format'
import { toCents } from '../banking/api'
import { useCreateFundRequest } from './api'

/** Step 1 of the form: the applicant's department, amount, purpose and date needed. */
export function NewRequestDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void
  onCreated: (id: number) => void
}) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const { state } = useAuth()
  const create = useCreateFundRequest()
  // A department leader asks for their own departments; the treasurer for any, and may
  // fill in the form for someone else.
  const scope = state.status === 'signedIn' ? state.me.permissions['requests.create'] : []
  const forAnyone = scope === null
  const departments = useQuery({
    queryKey: ['departments', 'active'],
    queryFn: () => unwrap(api.GET('/api/v1/departments')),
  })
  const english = i18n.resolvedLanguage === 'en'
  const options = (departments.data ?? [])
    .filter((d) => forAnyone || (scope ?? []).includes(d.id))
    .map((d) => ({ value: String(d.id), label: english ? d.name_en : d.name_sw }))

  const [departmentId, setDepartmentId] = useState('')
  const [amount, setAmount] = useState('')
  const [purpose, setPurpose] = useState('')
  const [neededBy, setNeededBy] = useState('')
  const [applicant, setApplicant] = useState('')
  const [problems, setProblems] = useState<Record<string, string>>({})

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const found: Record<string, string> = {}
    if (!departmentId) found.department = t('validation.required')
    const cents = toCents(amount)
    if (cents === null || cents <= 0) found.amount = t('requests.amountInvalid')
    if (purpose.trim().length < 3) found.purpose = t('validation.required')
    setProblems(found)
    if (Object.keys(found).length) return
    try {
      const made = await create.mutateAsync({
        department_id: Number(departmentId),
        amount_requested: (cents! / 100).toFixed(2),
        purpose: purpose.trim(),
        needed_by: neededBy || null,
        requester_name: applicant.trim() || null,
      })
      onClose()
      onCreated(made.id)
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('requests.new')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <Select
          label={t('requests.department')}
          placeholder={t('common.choose')}
          options={options}
          value={departmentId}
          error={problems.department}
          onChange={(e) => setDepartmentId(e.target.value)}
        />
        {forAnyone && (
          <TextField
            label={t('requests.applicant')}
            hint={t('requests.applicantHint')}
            maxLength={150}
            value={applicant}
            onChange={(e) => setApplicant(e.target.value)}
          />
        )}
        <div className="grid grid-cols-2 gap-4">
          <TextField
            label={t('requests.amountTzs')}
            inputMode="decimal"
            value={amount}
            error={problems.amount}
            onChange={(e) => setAmount(e.target.value)}
          />
          <TextField
            type="date"
            min={todayIso()}
            label={t('requests.neededBy')}
            value={neededBy}
            onChange={(e) => setNeededBy(e.target.value)}
          />
        </div>
        <TextArea
          label={t('requests.purpose')}
          maxLength={2000}
          rows={4}
          value={purpose}
          error={problems.purpose}
          onChange={(e) => setPurpose(e.target.value)}
        />
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('requests.send')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
