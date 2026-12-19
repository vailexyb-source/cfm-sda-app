// Quick periods for the date filters: this month, last month, this year, last year.
import { todayIso } from './format'

export interface DateRange {
  from: string
  to: string
}

export const RANGE_PRESETS = ['thisMonth', 'lastMonth', 'thisYear', 'lastYear'] as const
export type RangePreset = (typeof RANGE_PRESETS)[number]

const pad = (n: number) => String(n).padStart(2, '0')

/** "2026-12" → "2026-11". */
export function previousMonth(month: string): string {
  const [y, m] = month.split('-').map(Number)
  return m === 1 ? `${y - 1}-12` : `${y}-${pad(m - 1)}`
}

/** The first and last day of a month given as "YYYY-MM". */
export function monthRange(month: string): DateRange {
  const [y, m] = month.split('-').map(Number)
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate()
  return { from: `${month}-01`, to: `${month}-${pad(last)}` }
}

export function yearRange(year: number): DateRange {
  return { from: `${year}-01-01`, to: `${year}-12-31` }
}

export function presetRange(preset: RangePreset): DateRange {
  const today = todayIso()
  const month = today.slice(0, 7)
  const year = Number(today.slice(0, 4))
  switch (preset) {
    case 'thisMonth':
      return monthRange(month)
    case 'lastMonth':
      return monthRange(previousMonth(month))
    case 'thisYear':
      return yearRange(year)
    case 'lastYear':
      return yearRange(year - 1)
  }
}

/** The preset a range is exactly, if any (to highlight its button). */
export function matchingPreset(range: DateRange, presets: readonly RangePreset[]) {
  return presets.find((p) => {
    const r = presetRange(p)
    return r.from === range.from && r.to === range.to
  })
}
