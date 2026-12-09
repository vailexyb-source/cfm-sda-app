import { useTranslation } from 'react-i18next'

import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { todayIso } from '../../lib/format'
import { useBankAccounts, useFundAccounts } from '../finance/api'
import { useEnumOptions } from '../members/labels'
import { PAYMENT_METHODS, type PaymentMethod } from './api'
import type { Payment } from './payment'

export function PaymentFields({
  value,
  onChange,
  problems,
  departmentId,
}: {
  value: Payment
  onChange: (value: Payment) => void
  problems: Record<string, string>
  /** The department's own fund is listed first. */
  departmentId?: number
}) {
  const { t, i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  const funds = useFundAccounts()
  const banks = useBankAccounts()
  const methods = useEnumOptions('paymentMethod', PAYMENT_METHODS)
  // BRL-06: payments come only from local funds; trust money goes to the Conference.
  const local = (funds.data ?? [])
    .filter((f) => f.fund_type === 'LOCAL')
    .sort(
      (a, b) => Number(b.department_id === departmentId) - Number(a.department_id === departmentId),
    )
  const set = (part: Partial<Payment>) => onChange({ ...value, ...part })
  return (
    <>
      <div className="grid grid-cols-2 gap-4">
        <TextField
          type="date"
          max={todayIso()}
          label={t('vouchers.date')}
          value={value.pvDate}
          error={problems.pvDate}
          onChange={(e) => set({ pvDate: e.target.value })}
        />
        <Select
          label={t('vouchers.fund')}
          placeholder={t('common.choose')}
          options={local.map((f) => ({
            value: String(f.id),
            label: english ? f.name_en : f.name_sw,
          }))}
          value={value.fundId}
          error={problems.fund}
          onChange={(e) => set({ fundId: e.target.value })}
        />
      </div>
      <div className="grid grid-cols-2 gap-4">
        <Select
          label={t('vouchers.method')}
          options={methods}
          value={value.method}
          onChange={(e) => set({ method: e.target.value as PaymentMethod })}
        />
        <TextField
          label={t('vouchers.reference')}
          maxLength={60}
          value={value.reference}
          onChange={(e) => set({ reference: e.target.value })}
        />
      </div>
      {value.method !== 'CASH' && (
        <Select
          label={t('vouchers.bankAccount')}
          placeholder={t('common.none')}
          options={(banks.data ?? [])
            .filter((b) => b.fund_type === 'LOCAL')
            .map((b) => ({ value: String(b.id), label: b.name }))}
          value={value.bankId}
          onChange={(e) => set({ bankId: e.target.value })}
        />
      )}
    </>
  )
}
