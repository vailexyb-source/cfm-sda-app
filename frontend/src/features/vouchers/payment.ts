import { todayIso } from '../../lib/format'
import type { PaymentMethod } from './api'

/** How and from where a voucher pays: shared by new vouchers and paying a request. */
export interface Payment {
  pvDate: string
  fundId: string
  method: PaymentMethod
  reference: string
  bankId: string
}

export const NEW_PAYMENT: Payment = {
  pvDate: todayIso(),
  fundId: '',
  method: 'CASH',
  reference: '',
  bankId: '',
}

export function paymentProblems(p: Payment, t: (key: string) => string): Record<string, string> {
  const found: Record<string, string> = {}
  if (!p.pvDate) found.pvDate = t('validation.required')
  else if (p.pvDate > todayIso()) found.pvDate = t('validation.future')
  if (!p.fundId) found.fund = t('validation.required')
  return found
}

export function paymentBody(p: Payment) {
  return {
    pv_date: p.pvDate,
    fund_account_id: Number(p.fundId),
    payment_method: p.method,
    payment_ref: p.reference.trim() || null,
    bank_account_id: p.method !== 'CASH' && p.bankId ? Number(p.bankId) : null,
  }
}
