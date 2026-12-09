import { useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { api, unwrap } from '../../api/client'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { fromCents, toCents } from '../banking/api'
import { useCreateVoucher } from './api'
import { NEW_PAYMENT, paymentBody, paymentProblems, type Payment } from './payment'
import { PaymentFields } from './PaymentFields'

/** A voucher raised directly, e.g. for a utility bill (BR-EXP-06): it waits for approval. */
export function NewVoucherDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void
  onCreated: (id: number) => void
}) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const create = useCreateVoucher()
  const departments = useQuery({
    queryKey: ['departments', 'active'],
    queryFn: () => unwrap(api.GET('/api/v1/departments')),
  })
  const english = i18n.resolvedLanguage === 'en'
  const [departmentId, setDepartmentId] = useState('')
  const [payee, setPayee] = useState('')
  const [description, setDescription] = useState('')
  const [amount, setAmount] = useState('')
  const [payment, setPayment] = useState<Payment>(NEW_PAYMENT)
  const [problems, setProblems] = useState<Record<string, string>>({})

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const found = paymentProblems(payment, t)
    if (!departmentId) found.department = t('validation.required')
    if (!payee.trim()) found.payee = t('validation.required')
    if (!description.trim()) found.description = t('validation.required')
    const cents = toCents(amount)
    if (cents === null || cents <= 0) found.amount = t('requests.amountInvalid')
    setProblems(found)
    if (Object.keys(found).length) return
    try {
      const made = await create.mutateAsync({
        ...paymentBody(payment),
        department_id: Number(departmentId),
        payee: payee.trim(),
        description: description.trim(),
        amount: fromCents(cents!),
      })
      onClose()
      onCreated(made.id)
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('vouchers.new')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <Select
          label={t('vouchers.department')}
          placeholder={t('common.choose')}
          options={(departments.data ?? []).map((d) => ({
            value: String(d.id),
            label: english ? d.name_en : d.name_sw,
          }))}
          value={departmentId}
          error={problems.department}
          onChange={(e) => setDepartmentId(e.target.value)}
        />
        <div className="grid grid-cols-2 gap-4">
          <TextField
            label={t('vouchers.payee')}
            maxLength={150}
            value={payee}
            error={problems.payee}
            onChange={(e) => setPayee(e.target.value)}
          />
          <TextField
            label={t('vouchers.amountTzs')}
            inputMode="decimal"
            value={amount}
            error={problems.amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </div>
        <TextArea
          label={t('vouchers.description')}
          maxLength={500}
          value={description}
          error={problems.description}
          onChange={(e) => setDescription(e.target.value)}
        />
        <PaymentFields
          value={payment}
          onChange={setPayment}
          problems={problems}
          departmentId={departmentId ? Number(departmentId) : undefined}
        />
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('vouchers.prepare')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
