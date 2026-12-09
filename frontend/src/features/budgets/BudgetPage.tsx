import { useQuery } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { api, unwrap } from '../../api/client'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDateTime, formatMoney } from '../../lib/format'
import { fromCents, toCents } from '../banking/api'
import { useFundAccounts } from '../finance/api'
import { useBudget, useBudgetChange, type BudgetDetail, type BudgetLineIn } from './api'
import { BudgetStatusPill } from './BudgetStatusPill'

const FORMULA = /^PCT:([A-Z][A-Z0-9_]{1,29}):(\d{1,3}(?:\.\d{1,2})?)$/

export function BudgetPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const id = Number(useParams().id)
  const budget = useBudget(id)
  const change = useBudgetChange(id)
  const [dialog, setDialog] = useState<'approve' | 'copy' | null>(null)
  // Copying replaces a draft's lines: the editor then starts again from them.
  const [copies, setCopies] = useState(0)

  if (budget.isError) return <Alert tone="error">{errorMessage(budget.error)}</Alert>
  if (!budget.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  const b = budget.data
  const editing = b.allowed.includes('edit')

  const revise = async () => {
    try {
      const made = await change.mutateAsync({ action: 'revise' })
      void navigate(`/budgets/${made.id}`)
    } catch {
      // shown below
    }
  }

  return (
    <>
      <Link to="/budgets" className="text-brand-700 text-sm underline">
        {t('budgets.all')}
      </Link>
      <PageHeader
        title={t('budgets.titleOf', { year: b.fiscal_year, revision: b.revision_no })}
        subtitle={<BudgetStatusPill status={b.status} />}
        actions={
          <>
            {editing && (
              <Button variant="secondary" onClick={() => setDialog('copy')}>
                {t('budgets.copy')}
              </Button>
            )}
            {b.allowed.includes('revise') && (
              <Button disabled={change.isPending} onClick={() => void revise()}>
                {t('budgets.revise')}
              </Button>
            )}
            {b.allowed.includes('approve') && (
              <Button onClick={() => setDialog('approve')}>{t('budgets.approve')}</Button>
            )}
          </>
        }
      />
      {b.approved_by_name && (
        <p className="mb-4 text-sm text-slate-700">
          {t('budgets.approvedBy', {
            name: b.approved_by_name,
            at: formatDateTime(b.approved_at),
            minute: b.board_minute_ref,
          })}
        </p>
      )}
      {change.isError && !dialog && <Alert tone="error">{errorMessage(change.error)}</Alert>}
      {editing ? <Editor key={`${b.id}-${copies}`} budget={b} /> : <ReadOnly budget={b} />}
      {dialog === 'approve' && <ApproveDialog budget={b} onClose={() => setDialog(null)} />}
      {dialog === 'copy' && (
        <CopyDialog
          budget={b}
          onClose={() => setDialog(null)}
          onCopied={() => setCopies(copies + 1)}
        />
      )}
    </>
  )
}

function Section({
  title,
  total,
  children,
}: {
  title: string
  total: string
  children: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4" aria-label={title}>
      <h2 className="mb-2 font-semibold">{title}</h2>
      <table className="w-full text-sm">
        <tbody>{children}</tbody>
        <tfoot className="border-t border-slate-300 font-semibold">
          <tr>
            <th scope="row" className="py-1 text-left">
              {t('budgets.total')}
            </th>
            <td className="py-1 text-right tabular-nums" colSpan={2}>
              {total}
            </td>
          </tr>
        </tfoot>
      </table>
    </section>
  )
}

function ReadOnly({ budget }: { budget: BudgetDetail }) {
  const { t, i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  const groups = [
    {
      title: t('budgets.conference'),
      lines: budget.lines.filter((x) => x.line_type === 'INCOME' && x.fund_type === 'CONFERENCE'),
    },
    {
      title: t('budgets.local'),
      lines: budget.lines.filter((x) => x.line_type === 'INCOME' && x.fund_type !== 'CONFERENCE'),
    },
    { title: t('budgets.expenses'), lines: budget.lines.filter((x) => x.line_type === 'EXPENSE') },
  ].filter((g) => g.lines.length > 0)
  if (groups.length === 0) return <p className="text-sm text-slate-600">{t('budgets.noLines')}</p>
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      {groups.map((g) => (
        <Section
          key={g.title}
          title={g.title}
          total={formatMoney(fromCents(g.lines.reduce((s, x) => s + (toCents(x.amount) ?? 0), 0)))}
        >
          {g.lines.map((x) => (
            <tr key={x.id}>
              <td className="py-1 pr-2">
                {english ? x.name_en : x.name_sw}
                {x.formula && <span className="block text-xs text-slate-500">{x.formula}</span>}
              </td>
              <td className="py-1 text-right tabular-nums" colSpan={2}>
                {formatMoney(x.amount)}
              </td>
            </tr>
          ))}
        </Section>
      ))}
    </div>
  )
}

interface Other {
  label: string
  amount: string
}

/** A draft: an amount for every active fund and department, plus named income lines. */
function Editor({ budget }: { budget: BudgetDetail }) {
  const { t, i18n } = useTranslation()
  const errorMessage = useErrorMessage()
  const english = i18n.resolvedLanguage === 'en'
  const change = useBudgetChange(budget.id)
  const funds = useFundAccounts()
  const departments = useQuery({
    queryKey: ['departments', 'active'],
    queryFn: () => unwrap(api.GET('/api/v1/departments')),
  })
  const [amounts, setAmounts] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      budget.lines
        .filter((x) => x.fund_account_id || x.department_id)
        .map((x) => [
          x.fund_account_id ? `F${x.fund_account_id}` : `D${x.department_id}`,
          x.amount,
        ]),
    ),
  )
  const [formulas, setFormulas] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      budget.lines.filter((x) => x.formula).map((x) => [`F${x.fund_account_id}`, x.formula!]),
    ),
  )
  const [others, setOthers] = useState<Other[]>(() =>
    budget.lines
      .filter((x) => !x.fund_account_id && !x.department_id)
      .map((x) => ({ label: x.label ?? '', amount: x.amount })),
  )
  const [problems, setProblems] = useState<Record<string, string>>({})
  const [saved, setSaved] = useState(false)

  const active = funds.data ?? []
  const byCode = Object.fromEntries(active.map((f) => [f.code, f]))
  // A formula line shows what it will come to: n% of its base line.
  const cents = (key: string): number => {
    const formula = formulas[key]?.trim()
    const match = formula ? FORMULA.exec(formula) : null
    if (match) {
      const base = byCode[match[1]]
      const baseCents = base ? (toCents(amounts[`F${base.id}`] ?? '') ?? 0) : 0
      return Math.round((baseCents * Number(match[2])) / 100)
    }
    return toCents(amounts[key] ?? '') ?? 0
  }
  const sum = (keys: string[]) => formatMoney(fromCents(keys.reduce((s, k) => s + cents(k), 0)))
  const conference = active.filter((f) => f.fund_type === 'CONFERENCE')
  const local = active.filter((f) => f.fund_type === 'LOCAL')
  const depts = departments.data ?? []

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setSaved(false)
    const found: Record<string, string> = {}
    const lines: BudgetLineIn[] = []
    for (const f of active) {
      const key = `F${f.id}`
      const formula = formulas[key]?.trim() || null
      const text = amounts[key]?.trim() ?? ''
      if (formula && !FORMULA.test(formula)) found[key] = t('budgets.formulaInvalid')
      else if (formula)
        lines.push({ line_type: 'INCOME', fund_account_id: f.id, amount: '0', formula })
      else if (text) {
        const c = toCents(text)
        if (c === null || c < 0) found[key] = t('budgets.amountInvalid')
        else lines.push({ line_type: 'INCOME', fund_account_id: f.id, amount: fromCents(c) })
      }
    }
    others.forEach((o, i) => {
      if (!o.label.trim() && !o.amount.trim()) return
      const c = toCents(o.amount)
      if (!o.label.trim()) found[`O${i}`] = t('validation.required')
      else if (c === null || c < 0) found[`O${i}`] = t('budgets.amountInvalid')
      else lines.push({ line_type: 'INCOME', label: o.label.trim(), amount: fromCents(c) })
    })
    for (const d of depts) {
      const key = `D${d.id}`
      const text = amounts[key]?.trim() ?? ''
      if (!text) continue
      const c = toCents(text)
      if (c === null || c < 0) found[key] = t('budgets.amountInvalid')
      else lines.push({ line_type: 'EXPENSE', department_id: d.id, amount: fromCents(c) })
    }
    setProblems(found)
    if (Object.keys(found).length) return
    try {
      await change.mutateAsync({ action: 'save', lines, notes: budget.notes })
      setSaved(true)
    } catch {
      // shown below
    }
  }

  const amountField = (key: string, name: string) => (
    <TextField
      label={t('budgets.amountFor', { name })}
      hideLabel
      inputMode="decimal"
      value={amounts[key] ?? ''}
      error={problems[key]}
      disabled={Boolean(formulas[key]?.trim())}
      onChange={(e) => setAmounts({ ...amounts, [key]: e.target.value })}
    />
  )

  return (
    <form noValidate onSubmit={(e) => void submit(e)} className="space-y-6">
      <p className="text-sm text-slate-600">{t('budgets.editExplain')}</p>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title={t('budgets.conference')} total={sum(conference.map((f) => `F${f.id}`))}>
          {conference.map((f) => {
            const name = english ? f.name_en : f.name_sw
            const key = `F${f.id}`
            return (
              <tr key={f.id} className="align-top">
                <td className="py-1 pr-2">{name}</td>
                <td className="w-36 py-1">{amountField(key, name)}</td>
                <td className="w-40 py-1 pl-2">
                  <TextField
                    label={t('budgets.formulaFor', { name })}
                    hideLabel
                    placeholder={t('budgets.formulaPlaceholder')}
                    value={formulas[key] ?? ''}
                    onChange={(e) => setFormulas({ ...formulas, [key]: e.target.value })}
                  />
                  {formulas[key]?.trim() && (
                    <span className="text-xs text-slate-500 tabular-nums">
                      = {formatMoney(fromCents(cents(key)))}
                    </span>
                  )}
                </td>
              </tr>
            )
          })}
        </Section>
        <Section
          title={t('budgets.local')}
          total={formatMoney(
            fromCents(
              local.reduce((s, f) => s + cents(`F${f.id}`), 0) +
                others.reduce((s, o) => s + (toCents(o.amount) ?? 0), 0),
            ),
          )}
        >
          {local.map((f) => {
            const name = english ? f.name_en : f.name_sw
            return (
              <tr key={f.id} className="align-top">
                <td className="py-1 pr-2">{name}</td>
                <td className="w-36 py-1" colSpan={2}>
                  {amountField(`F${f.id}`, name)}
                </td>
              </tr>
            )
          })}
          {others.map((o, i) => (
            <tr key={`o${i}`} className="align-top">
              <td className="py-1 pr-2">
                <TextField
                  label={t('budgets.otherName', { n: i + 1 })}
                  hideLabel
                  placeholder={t('budgets.otherPlaceholder')}
                  maxLength={100}
                  value={o.label}
                  onChange={(e) =>
                    setOthers(others.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))
                  }
                />
              </td>
              <td className="w-36 py-1" colSpan={2}>
                <TextField
                  label={t('budgets.otherAmount', { n: i + 1 })}
                  hideLabel
                  inputMode="decimal"
                  value={o.amount}
                  error={problems[`O${i}`]}
                  onChange={(e) =>
                    setOthers(
                      others.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)),
                    )
                  }
                />
              </td>
            </tr>
          ))}
          <tr>
            <td colSpan={3} className="py-1">
              <button
                type="button"
                className="text-brand-700 text-sm underline"
                onClick={() => setOthers([...others, { label: '', amount: '' }])}
              >
                {t('budgets.addOther')}
              </button>
            </td>
          </tr>
        </Section>
      </div>
      <Section title={t('budgets.expenses')} total={sum(depts.map((d) => `D${d.id}`))}>
        {depts.map((d) => {
          const name = english ? d.name_en : d.name_sw
          return (
            <tr key={d.id} className="align-top">
              <td className="py-1 pr-2">{name}</td>
              <td className="w-44 py-1" colSpan={2}>
                {amountField(`D${d.id}`, name)}
              </td>
            </tr>
          )
        })}
      </Section>
      {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}
      {saved && <Alert tone="success">{t('common.saved')}</Alert>}
      <div className="flex justify-end">
        <Button type="submit" disabled={change.isPending}>
          {change.isPending ? t('common.wait') : t('budgets.save')}
        </Button>
      </div>
    </form>
  )
}

function ApproveDialog({ budget, onClose }: { budget: BudgetDetail; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const change = useBudgetChange(budget.id)
  const [minute, setMinute] = useState('')
  const [missing, setMissing] = useState(false)
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!minute.trim()) return setMissing(true)
    setMissing(false)
    try {
      await change.mutateAsync({ action: 'approve', minute: minute.trim() })
      onClose()
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('budgets.approve')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <p className="text-sm text-slate-700">
          {t('budgets.approveExplain', {
            income: formatMoney(
              fromCents(
                (toCents(budget.conference_income) ?? 0) + (toCents(budget.local_income) ?? 0),
              ),
            ),
            expense: formatMoney(budget.expense),
          })}
        </p>
        <TextField
          label={t('budgets.minute')}
          maxLength={60}
          value={minute}
          error={missing ? t('validation.required') : undefined}
          onChange={(e) => setMinute(e.target.value)}
        />
        {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={change.isPending}>
            {change.isPending ? t('common.wait') : t('budgets.approve')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

function CopyDialog({
  budget,
  onClose,
  onCopied,
}: {
  budget: BudgetDetail
  onClose: () => void
  onCopied: () => void
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const change = useBudgetChange(budget.id)
  const [source, setSource] = useState<'budget' | 'actuals'>('budget')
  const [year, setYear] = useState(String(budget.fiscal_year - 1))
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    try {
      await change.mutateAsync({ action: 'copy', source, year: Number(year) })
      onCopied()
      onClose()
    } catch {
      // shown below
    }
  }
  return (
    <Dialog title={t('budgets.copy')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <p className="text-sm text-slate-700">{t('budgets.copyExplain')}</p>
        <Select
          label={t('budgets.copySource')}
          options={[
            { value: 'budget', label: t('budgets.fromBudget') },
            { value: 'actuals', label: t('budgets.fromActuals') },
          ]}
          value={source}
          onChange={(e) => setSource(e.target.value as 'budget' | 'actuals')}
        />
        <TextField
          label={t('budgets.year')}
          inputMode="numeric"
          value={year}
          onChange={(e) => setYear(e.target.value)}
        />
        {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={change.isPending}>
            {change.isPending ? t('common.wait') : t('budgets.copy')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
