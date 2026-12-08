import { zodResolver } from '@hookform/resolvers/zod'
import { useCallback, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { applyServerErrors, required } from '../../lib/forms'
import { BANK_TYPES, FUND_TYPES, useEnumLabel, useEnumOptions } from '../members/labels'
import { useBankAccounts, useSaveBankAccount, type BankAccount, type FundType } from './api'

export function BankAccountsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const canEdit = useCan('finance.config')
  const accounts = useBankAccounts(true)
  const [editing, setEditing] = useState<BankAccount | null | undefined>(undefined)
  const close = useCallback(() => setEditing(undefined), [])

  return (
    <>
      <PageHeader
        title={t('finance.bank.title')}
        subtitle={t('finance.bank.explain')}
        actions={
          canEdit && <Button onClick={() => setEditing(null)}>{t('finance.bank.new')}</Button>
        }
      />
      {editing !== undefined && <BankDialog account={editing} onClose={close} />}
      {accounts.isError && <Alert tone="error">{errorMessage(accounts.error)}</Alert>}
      {accounts.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {accounts.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('finance.name')}</th>
                <th className="px-3 py-2">{t('finance.bank.institution')}</th>
                <th className="px-3 py-2">{t('finance.bank.type')}</th>
                <th className="px-3 py-2">{t('finance.bank.number')}</th>
                <th className="px-3 py-2">{t('finance.fundType')}</th>
                {canEdit && (
                  <th className="px-3 py-2">
                    <span className="sr-only">{t('common.edit')}</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {accounts.data.map((a) => (
                <tr
                  key={a.id}
                  className={`border-t border-slate-100 ${a.is_active ? '' : 'text-slate-400'}`}
                >
                  <td className="px-3 py-2">
                    {a.name}
                    {!a.is_active && <span className="ml-2 text-xs">({t('common.inactive')})</span>}
                  </td>
                  <td className="px-3 py-2">{a.institution}</td>
                  <td className="px-3 py-2">{label('bankType', a.account_type)}</td>
                  <td className="px-3 py-2 font-mono text-xs">
                    {a.account_no_last4 ? `•••• ${a.account_no_last4}` : ''}
                  </td>
                  <td className="px-3 py-2">{label('fundType', a.fund_type)}</td>
                  {canEdit && (
                    <td className="px-3 py-2 text-right">
                      <Button
                        variant="link"
                        aria-label={`${t('common.edit')} ${a.name}`}
                        onClick={() => setEditing(a)}
                      >
                        {t('common.edit')}
                      </Button>
                    </td>
                  )}
                </tr>
              ))}
              {accounts.data.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-3 py-6 text-center text-slate-500">
                    {t('finance.bank.none')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

const schema = z.object({
  name: required(100),
  institution: required(100),
  account_type: z.string().min(1, 'validation.required'),
  account_no_last4: z.string().refine((v) => v === '' || /^\d{4}$/.test(v), 'validation.last4'),
  fund_type: z.string().min(1, 'validation.required'),
  is_active: z.boolean(),
})
type Values = z.infer<typeof schema>

function BankDialog({ account, onClose }: { account: BankAccount | null; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const save = useSaveBankAccount(account?.id)
  const typeOptions = useEnumOptions('bankType', BANK_TYPES)
  const fundOptions = useEnumOptions('fundType', FUND_TYPES)
  const [failure, setFailure] = useState<unknown>(null)
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: account?.name ?? '',
      institution: account?.institution ?? '',
      account_type: account?.account_type ?? '',
      account_no_last4: account?.account_no_last4 ?? '',
      fund_type: account?.fund_type ?? '',
      is_active: account?.is_active ?? true,
    },
  })
  const err = (field: keyof Values) => {
    const message = errors[field]?.message
    return message ? t(message) : undefined
  }

  const onSubmit = async (v: Values) => {
    setFailure(null)
    const common = {
      name: v.name.trim(),
      institution: v.institution.trim(),
      account_no_last4: v.account_no_last4 || null,
    }
    try {
      await save.mutateAsync(
        account
          ? { ...common, is_active: v.is_active }
          : {
              ...common,
              account_type: v.account_type as BankAccount['account_type'],
              fund_type: v.fund_type as FundType,
            },
      )
      onClose()
    } catch (error) {
      if (!applyServerErrors(error, setError, Object.keys(schema.shape))) setFailure(error)
    }
  }

  return (
    <Dialog title={account ? t('finance.bank.edit') : t('finance.bank.new')} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <TextField
          label={t('finance.name')}
          hint={t('finance.bank.nameHint')}
          error={err('name')}
          {...register('name')}
        />
        <TextField
          label={t('finance.bank.institution')}
          error={err('institution')}
          {...register('institution')}
        />
        <Select
          label={t('finance.bank.type')}
          placeholder={t('common.choose')}
          options={typeOptions}
          disabled={account !== null}
          error={err('account_type')}
          {...register('account_type')}
        />
        <TextField
          label={t('finance.bank.last4')}
          hint={t('finance.bank.last4Hint')}
          inputMode="numeric"
          maxLength={4}
          error={err('account_no_last4')}
          {...register('account_no_last4')}
        />
        <Select
          label={t('finance.fundType')}
          placeholder={t('common.choose')}
          options={fundOptions}
          disabled={account !== null}
          error={err('fund_type')}
          {...register('fund_type')}
        />
        {account && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...register('is_active')} />
            {t('finance.inUse')}
          </label>
        )}
        {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? t('common.wait') : t('common.save')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
