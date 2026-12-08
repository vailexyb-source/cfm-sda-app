import { useEffect, useRef, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { formatMoney } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { GIVER_TYPES, PAYMENT_METHODS, type GiverType, type GridCategory } from './api'
import { GiverCell } from './GiverCell'
import {
  amountOk,
  blankRow,
  groupColumns,
  isBlank,
  rowTotal,
  withTrailingBlank,
  type Draft,
} from './grid'

const cell = 'rounded border px-2 py-1'

/**
 * The weekly grid as on paper: one row per receipt, one column per income category
 * (conference columns, then local). Enter in an amount moves down the column and opens
 * a new row at the bottom. Splits and the batch totals come back from the server on save.
 */
export function ReceiptGrid({
  categories,
  rows,
  onRows,
  errorKey,
}: {
  categories: GridCategory[]
  rows: Draft[]
  onRows: (rows: Draft[]) => void
  /** The row the server last refused. */
  errorKey: string | null
}) {
  const { t, i18n } = useTranslation()
  const label = useEnumLabel()
  const english = i18n.resolvedLanguage === 'en'
  const { conference, local, all } = groupColumns(categories)
  const table = useRef<HTMLTableElement>(null)
  // A cell to focus once the row it is on has been drawn (after Enter on the last row).
  const pendingFocus = useRef<string | null>(null)
  const focusCell = (name: string) =>
    table.current?.querySelector<HTMLInputElement>(`[data-cell="${name}"]`)?.focus()

  useEffect(() => {
    if (pendingFocus.current) focusCell(pendingFocus.current)
    pendingFocus.current = null
  })

  const update = (key: string, patch: Partial<Draft>) =>
    onRows(withTrailingBlank(rows.map((r) => (r.key === key ? { ...r, ...patch } : r))))
  const remove = (key: string) => onRows(withTrailingBlank(rows.filter((r) => r.key !== key)))

  const onAmountKey = (event: KeyboardEvent<HTMLInputElement>, index: number, column: number) => {
    if (event.key !== 'Enter') return
    event.preventDefault()
    const next = `${index + 1}:${column}`
    if (index === rows.length - 1) {
      pendingFocus.current = next
      onRows([...rows, blankRow()])
    } else {
      focusCell(next)
    }
  }

  const columnTotal = (id: number) =>
    rows.reduce((sum, r) => {
      const v = r.lines[String(id)] ?? ''
      return sum + (v.trim() && amountOk(v) ? Number(v.replaceAll(',', '')) : 0)
    }, 0)
  const grandTotal = rows.reduce((sum, r) => sum + rowTotal(r), 0)
  const name = (c: GridCategory) => (english ? c.name_en : c.name_sw)

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table ref={table} className="min-w-full text-sm">
        <thead className="bg-slate-100 text-left text-slate-700">
          <tr>
            <th rowSpan={2} className="px-2 py-1">
              {t('receipts.sno')}
            </th>
            <th rowSpan={2} className="px-2 py-1">
              {t('receipts.receiptNo')}
            </th>
            <th rowSpan={2} className="px-2 py-1">
              {t('receipts.giver')}
            </th>
            {conference.length > 0 && (
              <th colSpan={conference.length} className="bg-sky-50 px-2 py-1 text-center">
                {label('fundType', 'CONFERENCE')}
              </th>
            )}
            {local.length > 0 && (
              <th colSpan={local.length} className="bg-amber-50 px-2 py-1 text-center">
                {label('fundType', 'LOCAL')}
              </th>
            )}
            <th rowSpan={2} className="px-2 py-1 text-right">
              {t('receipts.total')}
            </th>
            <th rowSpan={2} className="px-2 py-1">
              {t('receipts.payment')}
            </th>
            <th rowSpan={2} className="px-2 py-1">
              <span className="sr-only">{t('receipts.removeRow')}</span>
            </th>
          </tr>
          <tr>
            {all.map((c) => (
              <th
                key={c.id}
                title={c.code}
                className={`px-2 py-1 text-xs font-medium ${
                  c.grid_group === 'CONFERENCE' ? 'bg-sky-50' : 'bg-amber-50'
                }`}
              >
                {name(c)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, index) => {
            const number = index + 1
            const blank = isBlank(r)
            return (
              <tr
                key={r.key}
                className={`border-t border-slate-100 ${r.key === errorKey ? 'bg-red-50' : ''}`}
              >
                <td className="px-2 py-1 text-slate-500 tabular-nums">{number}</td>
                <td className="px-2 py-1">
                  <input
                    value={r.receipt_no}
                    maxLength={30}
                    aria-label={t('receipts.receiptNoOf', { row: number })}
                    placeholder={r.id === null ? t('receipts.auto') : ''}
                    className={`${cell} w-28 border-slate-300`}
                    onChange={(e) => update(r.key, { receipt_no: e.target.value })}
                  />
                </td>
                <td className="px-2 py-1">
                  <div className="flex gap-1">
                    <select
                      value={r.giver_type}
                      aria-label={t('receipts.giverTypeOf', { row: number })}
                      className={`${cell} border-slate-300`}
                      onChange={(e) =>
                        update(r.key, {
                          giver_type: e.target.value as GiverType,
                          member_id: null,
                          household_id: null,
                        })
                      }
                    >
                      {GIVER_TYPES.map((g) => (
                        <option key={g} value={g}>
                          {label('giverType', g)}
                        </option>
                      ))}
                    </select>
                    <GiverCell
                      row={r}
                      rowNumber={number}
                      invalid={r.key === errorKey}
                      onChange={(patch) => update(r.key, patch)}
                    />
                  </div>
                </td>
                {all.map((c, column) => {
                  const value = r.lines[String(c.id)] ?? ''
                  const ok = amountOk(value)
                  return (
                    <td key={c.id} className="px-1 py-1">
                      <input
                        value={value}
                        inputMode="decimal"
                        data-cell={`${index}:${column}`}
                        aria-label={`${name(c)}, ${t('receipts.row', { row: number })}`}
                        aria-invalid={!ok || undefined}
                        className={`${cell} w-24 text-right tabular-nums ${
                          ok ? 'border-slate-300' : 'border-red-500 bg-red-50'
                        }`}
                        onChange={(e) =>
                          update(r.key, { lines: { ...r.lines, [String(c.id)]: e.target.value } })
                        }
                        onKeyDown={(e) => onAmountKey(e, index, column)}
                      />
                    </td>
                  )
                })}
                <td className="px-2 py-1 text-right font-medium tabular-nums">
                  {blank ? '' : formatMoney(rowTotal(r))}
                </td>
                <td className="px-2 py-1">
                  <div className="flex gap-1">
                    <select
                      value={r.payment_method}
                      aria-label={t('receipts.paymentOf', { row: number })}
                      className={`${cell} border-slate-300`}
                      onChange={(e) =>
                        update(r.key, { payment_method: e.target.value as Draft['payment_method'] })
                      }
                    >
                      {PAYMENT_METHODS.map((m) => (
                        <option key={m} value={m}>
                          {label('paymentMethod', m)}
                        </option>
                      ))}
                    </select>
                    {r.payment_method !== 'CASH' && (
                      <input
                        value={r.payment_ref}
                        maxLength={50}
                        aria-label={t('receipts.refOf', { row: number })}
                        placeholder={t('receipts.ref')}
                        className={`${cell} w-28 border-slate-300`}
                        onChange={(e) => update(r.key, { payment_ref: e.target.value })}
                      />
                    )}
                  </div>
                </td>
                <td className="px-2 py-1">
                  {!blank && (
                    <button
                      type="button"
                      aria-label={t('receipts.removeRowOf', { row: number })}
                      className="rounded px-2 text-slate-500 hover:bg-red-50 hover:text-red-700"
                      onClick={() => remove(r.key)}
                    >
                      ×
                    </button>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
        <tfoot className="border-t-2 border-slate-300 bg-slate-50 font-medium">
          <tr>
            <td colSpan={3} className="px-2 py-2">
              {t('receipts.columnTotals')}
            </td>
            {all.map((c) => (
              <td key={c.id} className="px-2 py-2 text-right tabular-nums">
                {formatMoney(columnTotal(c.id))}
              </td>
            ))}
            <td className="px-2 py-2 text-right tabular-nums">{formatMoney(grandTotal)}</td>
            <td colSpan={2} />
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
