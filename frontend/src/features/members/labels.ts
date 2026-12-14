import { useTranslation } from 'react-i18next'

import type { Option } from '../../components/ui/Select'

export const STATUSES = [
  'ACTIVE',
  'NON_MEMBER',
  'INACTIVE',
  'TRANSFERRED_OUT',
  'DECEASED',
  'REMOVED',
] as const
export const GENDERS = ['M', 'F'] as const
export const MARITAL_STATUSES = ['SINGLE', 'MARRIED', 'WIDOWED', 'DIVORCED', 'SEPARATED'] as const
export const HOUSEHOLD_ROLES = ['HEAD', 'SPOUSE', 'CHILD', 'RELATIVE', 'OTHER'] as const
export const JOIN_METHODS = ['BAPTISM', 'PROFESSION_OF_FAITH', 'TRANSFER_IN', 'OTHER'] as const
export const AGE_BANDS = ['0-12', '13-18', '19-35', '36-59', '60+', 'UNKNOWN'] as const

export type EnumGroup =
  | 'status'
  | 'gender'
  | 'marital'
  | 'householdRole'
  | 'joinMethod'
  | 'ageBand'
  | 'fundType'
  | 'bankType'
  | 'proposalStatus'
  | 'batchStatus'
  | 'batchType'
  | 'giverType'
  | 'paymentMethod'
  | 'recordStatus'
  | 'requestStatus'
  | 'requestStep'
  | 'stepDecision'
  | 'voucherStatus'
  | 'budgetStatus'
  | 'termStatus'
  | 'appointmentStatus'
  | 'transferStatus'
  | 'direction'
  | 'assetStatus'
  | 'condition'
  | 'acquisitionMethod'
  | 'expiryType'
  | 'disposalMethod'
  | 'disposalStatus'
  | 'assetEvent'

export const FUND_TYPES = ['CONFERENCE', 'LOCAL'] as const
export const BANK_TYPES = ['BANK', 'MOBILE_MONEY', 'CASH'] as const

/** Fields whose stored values are enum codes, for showing them in the change history. */
export const ENUM_FIELDS: Record<string, EnumGroup> = {
  membership_status: 'status',
  gender: 'gender',
  marital_status: 'marital',
  household_role: 'householdRole',
  join_method: 'joinMethod',
}

/** Translated label of an enum code ("ACTIVE" → "Hai"). */
export function useEnumLabel() {
  const { t } = useTranslation()
  return (group: EnumGroup, value: string | null | undefined) =>
    value ? t(`enums.${group}.${value}`, { defaultValue: value }) : ''
}

export function useEnumOptions(group: EnumGroup, values: readonly string[]): Option[] {
  const label = useEnumLabel()
  return values.map((value) => ({ value, label: label(group, value) }))
}
