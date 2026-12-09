import { useId, useMemo, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { formatMoney } from '../../lib/format'
import type { MonthTotals } from './api'

/** Categorical slots 1-3 of the validated palette (blue, orange, aqua), fixed order. */
const SERIES = [
  { key: 'conference', color: '#257de0' },
  { key: 'local', color: '#f47230' },
  { key: 'spent', color: '#00b894' },
] as const
type SeriesKey = (typeof SERIES)[number]['key']

const W = 640
const H = 260
const M = { top: 16, right: 120, bottom: 28, left: 52 }
const PLOT_W = W - M.left - M.right
const PLOT_H = H - M.top - M.bottom

/** A round top for the y axis and its step: 1, 2 or 5 × 10^n, four steps. */
function niceScale(max: number): { top: number; step: number } {
  if (max <= 0) return { top: 4, step: 1 }
  const raw = max / 4
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map((f) => f * power).find((s) => s >= raw) ?? 10 * power
  return { top: step * 4, step }
}

function compact(value: number): string {
  return new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(
    value,
  )
}

/** Moves end labels apart so they never overlap (at least `gap` px), keeping their order. */
function spread(ys: number[], gap: number): number[] {
  const order = ys.map((y, i) => [y, i] as const).sort((a, b) => a[0] - b[0])
  const out = [...ys]
  let last = -Infinity
  for (const [y, i] of order) {
    out[i] = Math.max(y, last + gap)
    last = out[i]
  }
  return out
}

/** Income and spending over the last 12 months: three lines on one axis. */
export function TrendChart({ months }: { months: MonthTotals[] }) {
  const { t, i18n } = useTranslation()
  const titleId = useId()
  const [active, setActive] = useState<number | null>(null)
  const name = (key: SeriesKey) => t(`dashboard.series.${key}`)
  const monthName = (m: MonthTotals, style: 'short' | 'long') =>
    new Intl.DateTimeFormat(i18n.language, {
      month: style,
      year: style === 'long' ? 'numeric' : undefined,
    }).format(new Date(m.year, m.month - 1, 1))

  const values = useMemo(() => SERIES.map((s) => months.map((m) => Number(m[s.key]))), [months])
  const { top, step } = niceScale(Math.max(0, ...values.flat()))
  const x = (i: number) => M.left + (months.length > 1 ? (i * PLOT_W) / (months.length - 1) : 0)
  const y = (v: number) => M.top + PLOT_H - (v / top) * PLOT_H
  const ticks = Array.from({ length: 5 }, (_, i) => i * step)
  const last = months.length - 1
  const labelYs = spread(
    values.map((v) => y(v[last])),
    14,
  )

  function pick(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const px = ((event.clientX - box.left) / box.width) * W
    const i = Math.round(((px - M.left) / PLOT_W) * last)
    setActive(Math.min(last, Math.max(0, i)))
  }

  function key(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault()
      const by = event.key === 'ArrowRight' ? 1 : -1
      setActive((i) => Math.min(last, Math.max(0, (i ?? (by > 0 ? -1 : last + 1)) + by)))
    } else if (event.key === 'Escape') {
      setActive(null)
    }
  }

  return (
    <figure className="rounded-lg border border-slate-200 bg-white p-4">
      <figcaption id={titleId} className="font-semibold">
        {t('dashboard.trend')}
      </figcaption>
      <ul
        className="mt-2 flex flex-wrap gap-4 text-xs text-slate-700"
        aria-label={t('dashboard.legend')}
      >
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <span
              aria-hidden
              className="inline-block h-0.5 w-4 rounded"
              style={{ background: s.color }}
            />
            {name(s.key)}
          </li>
        ))}
      </ul>
      <div className="relative mt-2">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="focus-visible:outline-brand-500 h-auto w-full touch-none rounded focus:outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
          role="img"
          aria-labelledby={titleId}
          aria-describedby={`${titleId}-help`}
          tabIndex={0}
          onPointerMove={pick}
          onPointerLeave={() => setActive(null)}
          onKeyDown={key}
          onBlur={() => setActive(null)}
        >
          {ticks.map((v) => (
            <g key={v}>
              <line
                x1={M.left}
                x2={M.left + PLOT_W}
                y1={y(v)}
                y2={y(v)}
                stroke="#e2e8f0"
                strokeWidth={1}
              />
              <text
                x={M.left - 8}
                y={y(v)}
                dy="0.32em"
                textAnchor="end"
                fontSize={11}
                fill="#475569"
              >
                {compact(v)}
              </text>
            </g>
          ))}
          {months.map((m, i) => (
            <text
              key={`${m.year}-${m.month}`}
              x={x(i)}
              y={H - 8}
              textAnchor="middle"
              fontSize={11}
              fill="#475569"
            >
              {monthName(m, 'short')}
            </text>
          ))}
          {active !== null && (
            <line
              x1={x(active)}
              x2={x(active)}
              y1={M.top}
              y2={M.top + PLOT_H}
              stroke="#94a3b8"
              strokeWidth={1}
            />
          )}
          {SERIES.map((s, n) => (
            <g key={s.key}>
              <polyline
                points={values[n].map((v, i) => `${x(i)},${y(v)}`).join(' ')}
                fill="none"
                stroke={s.color}
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
              />
              <circle
                cx={x(active ?? last)}
                cy={y(values[n][active ?? last])}
                r={4}
                fill={s.color}
                stroke="#fff"
                strokeWidth={2}
              />
              <text
                x={M.left + PLOT_W + 10}
                y={labelYs[n]}
                dy="0.32em"
                fontSize={11}
                fill="#334155"
              >
                {name(s.key)}
              </text>
            </g>
          ))}
        </svg>
        {active !== null && (
          <div
            role="status"
            className="pointer-events-none absolute top-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm"
            style={{
              left: `${(x(active) / W) * 100}%`,
              transform: active > last / 2 ? 'translateX(calc(-100% - 8px))' : 'translateX(8px)',
            }}
          >
            <p className="mb-1 text-slate-600">{monthName(months[active], 'long')}</p>
            {SERIES.map((s, n) => (
              <p key={s.key} className="flex items-center gap-2 whitespace-nowrap">
                <span
                  aria-hidden
                  className="inline-block h-0.5 w-3 rounded"
                  style={{ background: s.color }}
                />
                <span className="font-semibold text-slate-900 tabular-nums">
                  {formatMoney(values[n][active])}
                </span>
                <span className="text-slate-600">{name(s.key)}</span>
              </p>
            ))}
          </div>
        )}
      </div>
      <p id={`${titleId}-help`} className="sr-only">
        {t('dashboard.chartHelp')}
      </p>
      <details className="mt-3 text-sm">
        <summary className="text-brand-700 cursor-pointer">{t('dashboard.showTable')}</summary>
        <div className="mt-2 overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-1.5 text-left">{t('dashboard.month')}</th>
                {SERIES.map((s) => (
                  <th key={s.key} className="px-3 py-1.5 text-right">
                    {name(s.key)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {months.map((m, i) => (
                <tr key={`${m.year}-${m.month}`} className="border-t border-slate-100">
                  <th scope="row" className="px-3 py-1.5 text-left font-normal">
                    {monthName(m, 'long')}
                  </th>
                  {SERIES.map((s, n) => (
                    <td key={s.key} className="px-3 py-1.5 text-right tabular-nums">
                      {formatMoney(values[n][i])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  )
}
