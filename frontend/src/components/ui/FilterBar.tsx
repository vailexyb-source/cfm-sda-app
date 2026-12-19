import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import {
  matchingPreset,
  presetRange,
  previousMonth,
  RANGE_PRESETS,
  type DateRange,
  type RangePreset,
} from '../../lib/periods'
import { todayIso } from '../../lib/format'
import { TextField } from './TextField'

/**
 * The filter card at the top of a list or report: the fields in one row on a wide screen
 * (two per row on a tablet, one on a phone), actions such as downloads at the end of the
 * row, and an optional footer row for quick periods. `columns` sets the wide-screen grid,
 * e.g. "lg:grid-cols-4" or "lg:grid-cols-[13rem_1fr_11rem_11rem]".
 */
export function FilterBar({
  children,
  actions,
  footer,
  columns = 'lg:grid-cols-4',
}: {
  children: ReactNode
  actions?: ReactNode
  footer?: ReactNode
  columns?: string
}) {
  return (
    <div className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end">
        <div className={`grid flex-1 grid-cols-1 items-end gap-4 sm:grid-cols-2 ${columns}`}>
          {children}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {footer && (
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
          {footer}
        </div>
      )}
    </div>
  )
}

/** Small pill buttons, one of them pressed (quick periods). */
export function Chips<K extends string>({
  label,
  items,
  pressed,
  onPick,
}: {
  label: string
  items: { key: K; label: string }[]
  pressed: K | undefined
  onPick: (key: K) => void
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap items-center gap-2">
      <span className="mr-1 text-xs font-medium text-slate-500">{label}</span>
      {items.map((item) => (
        <button
          key={item.key}
          type="button"
          aria-pressed={pressed === item.key}
          onClick={() => onPick(item.key)}
          className={`focus-visible:outline-brand-600 rounded-full border px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 ${
            pressed === item.key
              ? 'border-brand-600 bg-brand-50 text-brand-900'
              : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
          }`}
        >
          {item.label}
        </button>
      ))}
    </div>
  )
}

/** Quick periods for a from–to filter. */
export function RangePresets({
  value,
  onChange,
  presets = RANGE_PRESETS,
}: {
  value: DateRange
  onChange: (next: DateRange) => void
  presets?: readonly RangePreset[]
}) {
  const { t } = useTranslation()
  return (
    <Chips
      label={t('filters.quickPeriods')}
      items={presets.map((key) => ({ key, label: t(`filters.${key}`) }))}
      pressed={matchingPreset(value, presets)}
      onPick={(key) => onChange(presetRange(key))}
    />
  )
}

/** Quick months for a month filter ("YYYY-MM"): this month and last month. */
export function MonthPresets({
  value,
  onChange,
}: {
  value: string
  onChange: (month: string) => void
}) {
  const { t } = useTranslation()
  const thisMonth = todayIso().slice(0, 7)
  const months = { thisMonth, lastMonth: previousMonth(thisMonth) }
  const pressed = (Object.keys(months) as (keyof typeof months)[]).find((k) => months[k] === value)
  return (
    <Chips
      label={t('filters.quickPeriods')}
      items={[
        { key: 'thisMonth' as const, label: t('filters.thisMonth') },
        { key: 'lastMonth' as const, label: t('filters.lastMonth') },
      ]}
      pressed={pressed}
      onPick={(key) => onChange(months[key])}
    />
  )
}

/** A checkbox the height of a field, so it lines up in a filter row. */
export function FilterCheckbox({
  label,
  checked,
  onChange,
}: {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
}) {
  return (
    <label
      className={`has-[:focus-visible]:outline-brand-600 flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm shadow-sm transition-colors has-[:focus-visible]:outline-2 ${
        checked
          ? 'border-brand-600 bg-brand-50 text-brand-900'
          : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
      }`}
    >
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="accent-brand-700 h-4 w-4"
      />
      <span className="truncate">{label}</span>
    </label>
  )
}

/** "From" and "To" date fields, each kept on its own side of the other. */
export function DateRangeFields({
  value,
  onChange,
  fromLabel,
  toLabel,
}: {
  value: DateRange
  onChange: (next: DateRange) => void
  fromLabel?: string
  toLabel?: string
}) {
  const { t } = useTranslation()
  return (
    <>
      <TextField
        type="date"
        label={fromLabel ?? t('reports.lists.from')}
        value={value.from}
        max={value.to || undefined}
        onChange={(e) => onChange({ ...value, from: e.target.value })}
      />
      <TextField
        type="date"
        label={toLabel ?? t('reports.lists.to')}
        value={value.to}
        min={value.from || undefined}
        onChange={(e) => onChange({ ...value, to: e.target.value })}
      />
    </>
  )
}
