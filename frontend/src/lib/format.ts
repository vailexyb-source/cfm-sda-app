// Display formats (System Design §4.4): dates DD/MM/YYYY.

/** "2026-12-05" or an ISO date-time → "05/12/2026". Empty for null. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const [y, m, d] = value.slice(0, 10).split('-')
  return `${d}/${m}/${y}`
}

/** ISO date-time → "05/12/2026 14:30" in the browser's time zone. */
/** The server stores times in UTC and sends them without a zone ("2026-12-19T20:15:00"):
 * read them as UTC, not as the browser's local time, which would shift them by hours. */
export function parseServerTime(value: string): Date {
  const zoned = /(Z|[+-]\d{2}:?\d{2})$/i.test(value) || !value.includes('T')
  return new Date(zoned ? value : `${value}Z`)
}

/** A server time in the browser's (the church's) time zone: DD/MM/YYYY HH:MM. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return ''
  const date = parseServerTime(value)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()} ${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`
}

/** Today as YYYY-MM-DD in the browser's time zone (the value of an <input type=date>). */
export function todayIso(): string {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

const MONEY = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** "18333.3" → "18,333.30" (shillings, always two decimals). Empty for null. */
export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return ''
  return MONEY.format(Number(value))
}
