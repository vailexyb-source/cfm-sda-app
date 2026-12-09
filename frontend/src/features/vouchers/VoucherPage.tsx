import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { ReasonDialog } from '../../components/ui/ReasonDialog'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { useVoucher, useVoucherAction, type VoucherAction } from './api'
import { VoucherStatusPill } from './VoucherStatusPill'

/** The Hati ya Malipo: one voucher, its signatures, and the next step. */
export function VoucherPage() {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const label = useEnumLabel()
  const id = Number(useParams().id)
  const voucher = useVoucher(id)
  const act = useVoucherAction(id)
  const [voiding, setVoiding] = useState(false)
  const english = i18n.resolvedLanguage === 'en'

  if (voucher.isError) return <Alert tone="error">{errorMessage(voucher.error)}</Alert>
  if (!voucher.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  const v = voucher.data
  const run = (action: VoucherAction) => {
    if (action === 'void') setVoiding(true)
    else act.mutate({ action })
  }

  return (
    <>
      <Link to="/vouchers" className="text-brand-700 text-sm underline">
        {t('vouchers.all')}
      </Link>
      <PageHeader
        title={t('vouchers.form', { no: v.pv_no })}
        subtitle={<VoucherStatusPill status={v.status} />}
        actions={v.allowed.map((action) => (
          <Button
            key={action}
            variant={action === 'void' ? 'secondary' : 'primary'}
            disabled={act.isPending}
            onClick={() => run(action)}
          >
            {t(`vouchers.actions.${action}`)}
          </Button>
        ))}
      />
      {act.isError && <Alert tone="error">{errorMessage(act.error)}</Alert>}
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm md:grid-cols-3">
          <Item label={t('vouchers.date')}>{formatDate(v.pv_date)}</Item>
          <Item label={t('vouchers.department')}>
            {english ? v.department_name_en : v.department_name_sw}
          </Item>
          <Item label={t('vouchers.fund')}>{english ? v.fund_name_en : v.fund_name_sw}</Item>
          <Item label={t('vouchers.payee')}>{v.payee}</Item>
          <Item label={t('vouchers.amount')}>
            <span className="font-semibold tabular-nums">{formatMoney(v.amount)}</span>
          </Item>
          <Item label={t('vouchers.method')}>
            {label('paymentMethod', v.payment_method)}
            {v.payment_ref && ` · ${v.payment_ref}`}
            {v.bank_account_name && ` · ${v.bank_account_name}`}
          </Item>
          <div className="col-span-2 md:col-span-3">
            <dt className="text-xs text-slate-500">{t('vouchers.description')}</dt>
            <dd className="whitespace-pre-line">{v.description}</dd>
          </div>
          {v.fund_request_id && (
            <Item label={t('vouchers.request')}>
              <Link
                to={`/fund-requests/${v.fund_request_id}`}
                className="text-brand-700 font-mono underline"
              >
                {v.request_no}
              </Link>
            </Item>
          )}
        </dl>
        <h2 className="mt-6 mb-2 font-semibold">{t('vouchers.signatures')}</h2>
        <ul className="space-y-1 text-sm">
          <li>
            {t('vouchers.preparedBy')}: {v.prepared_by_name} · {formatDateTime(v.created_at)}
          </li>
          {v.approved_by_name && (
            <li>
              {t('vouchers.approvedBy')}: {v.approved_by_name} · {formatDateTime(v.approved_at)}
            </li>
          )}
          {v.posted_by_name && (
            <li>
              {t('vouchers.postedBy')}: {v.posted_by_name} · {formatDateTime(v.posted_at)}
            </li>
          )}
          {v.voided_by_name && (
            <li className="text-red-800">
              {t('vouchers.voidedBy')}: {v.voided_by_name} · {formatDateTime(v.voided_at)} — “
              {v.void_reason}”
            </li>
          )}
        </ul>
      </section>
      {voiding && (
        <ReasonDialog
          title={t('vouchers.actions.void')}
          intro={t('vouchers.voidIntro')}
          required
          action={t('vouchers.actions.void')}
          onConfirm={(reason) => act.mutateAsync({ action: 'void', reason })}
          onClose={() => setVoiding(false)}
        />
      )}
    </>
  )
}

function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}
