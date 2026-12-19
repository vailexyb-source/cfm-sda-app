// The grid's rows as typed, and how they become the API's rows.
import type { GiverType, GridCategory, GridRow, PaymentMethod, Receipt } from './api'

export interface Draft {
  key: string
  id: number | null
  receipt_no: string
  giver_type: GiverType
  member_id: number | null
  household_id: number | null
  giver_name: string
  payment_method: PaymentMethod
  payment_ref: string
  /** Category id → amount as typed. */
  lines: Record<string, string>
}

let counter = 0
const nextKey = () => `new-${++counter}`

export function blankRow(): Draft {
  return {
    key: nextKey(),
    id: null,
    receipt_no: '',
    giver_type: 'MEMBER',
    member_id: null,
    household_id: null,
    giver_name: '',
    payment_method: 'CASH',
    payment_ref: '',
    lines: {},
  }
}

/** "10000.00" → "10000", "12.50" → "12.50": what a person would have typed. */
function typed(amount: string): string {
  return amount.endsWith('.00') ? amount.slice(0, -3) : amount
}

export function fromReceipt(r: Receipt): Draft {
  return {
    key: `r-${r.id}`,
    id: r.id,
    receipt_no: r.receipt_no,
    giver_type: r.giver_type,
    member_id: r.member_id,
    household_id: r.household_id,
    giver_name: r.giver_name,
    payment_method: r.payment_method,
    payment_ref: r.payment_ref ?? '',
    lines: Object.fromEntries(Object.entries(r.lines).map(([id, a]) => [id, typed(a)])),
  }
}

const AMOUNT = /^\d{1,10}(\.\d{1,2})?$/

/** An amount cell is fine when empty or a shilling amount with at most two decimals. */
export function amountOk(value: string): boolean {
  const v = value.trim().replaceAll(',', '')
  return v === '' || AMOUNT.test(v)
}

function amount(value: string): string {
  return value.trim().replaceAll(',', '')
}

/** A row nobody has started: left out when saving. */
export function isBlank(d: Draft): boolean {
  return (
    d.id === null &&
    !d.receipt_no.trim() &&
    !d.giver_name.trim() &&
    Object.values(d.lines).every((v) => !v.trim())
  )
}

export function rowTotal(d: Draft): number {
  return Object.values(d.lines).reduce(
    (sum, v) => sum + (amountOk(v) && v.trim() ? Number(amount(v)) : 0),
    0,
  )
}

export function toGridRow(d: Draft): GridRow {
  const named = d.giver_type === 'VISITOR' || d.giver_type === 'ANONYMOUS'
  return {
    id: d.id,
    receipt_no: d.receipt_no.trim() || null,
    giver_type: d.giver_type,
    member_id: d.giver_type === 'MEMBER' ? d.member_id : null,
    household_id: d.giver_type === 'HOUSEHOLD' ? d.household_id : null,
    giver_name: named ? d.giver_name.trim() || null : null,
    payment_method: d.payment_method,
    payment_ref: d.payment_method === 'CASH' ? null : d.payment_ref.trim() || null,
    lines: Object.fromEntries(
      Object.entries(d.lines)
        .filter(([, v]) => v.trim() && Number(amount(v)) > 0)
        .map(([id, v]) => [id, amount(v)]),
    ),
  }
}

/** Conference columns first, then local: the order of the paper grid. */
export function groupColumns(categories: GridCategory[]) {
  const conference = categories.filter((c) => c.grid_group === 'CONFERENCE')
  const local = categories.filter((c) => c.grid_group === 'LOCAL')
  return { conference, local, all: [...conference, ...local] }
}

/** Rows kept on this device, back in the grid: saved rows keep their key, new rows get
 * fresh keys (the counter starts again after a reload, so old ones could clash). */
export function restored(rows: Draft[]): Draft[] {
  return withTrailingBlank(
    rows.map((r) => ({ ...r, key: r.id === null ? nextKey() : `r-${r.id}` })),
  )
}

/** Keeps one empty row at the bottom to type into. */
export function withTrailingBlank(rows: Draft[]): Draft[] {
  return rows.length && isBlank(rows[rows.length - 1]) ? rows : [...rows, blankRow()]
}

/** The most recent Saturday (today when it is Saturday), as YYYY-MM-DD. */
export function lastSabbath(today: string): string {
  const date = new Date(`${today}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 1) % 7))
  return date.toISOString().slice(0, 10)
}
