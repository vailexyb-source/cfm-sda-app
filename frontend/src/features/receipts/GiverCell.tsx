import { useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useGivers, type Giver } from './api'
import type { Draft } from './grid'

/** Waits until typing pauses, so the server is asked once per name, not per key. */
function useSettled(value: string, ms = 250): string {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms)
    return () => clearTimeout(timer)
  }, [value, ms])
  return settled
}

/**
 * Members and households are chosen from a type-ahead (only those who may give, BRL-09);
 * visitors and anonymous plate offerings are typed.
 */
export function GiverCell({
  row,
  rowNumber,
  invalid,
  onChange,
}: {
  row: Draft
  rowNumber: number
  invalid: boolean
  onChange: (patch: Partial<Draft>) => void
}) {
  const { t } = useTranslation()
  const listId = useId()
  const chooses = row.giver_type === 'MEMBER' || row.giver_type === 'HOUSEHOLD'
  const chosen = row.giver_type === 'MEMBER' ? row.member_id : row.household_id
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const search = useSettled(chooses && open && chosen === null ? row.giver_name : '')
  const givers = useGivers(search)
  const matches = (givers.data ?? []).filter((g) => g.giver_type === row.giver_type)
  const showList = open && chooses && chosen === null && matches.length > 0

  const choose = (g: Giver) => {
    onChange(
      g.giver_type === 'MEMBER'
        ? { member_id: g.id, household_id: null, giver_name: g.name }
        : { household_id: g.id, member_id: null, giver_name: g.name },
    )
    setOpen(false)
  }

  return (
    <div className="relative">
      <input
        value={row.giver_name}
        aria-label={t('receipts.giverOf', { row: rowNumber })}
        aria-invalid={invalid || undefined}
        placeholder={
          row.giver_type === 'ANONYMOUS' ? t('receipts.anonymousName') : t('receipts.typeName')
        }
        role={chooses ? 'combobox' : undefined}
        aria-expanded={chooses ? showList : undefined}
        aria-controls={chooses ? listId : undefined}
        aria-autocomplete={chooses ? 'list' : undefined}
        className={`w-48 rounded border px-2 py-1 ${invalid ? 'border-red-500' : 'border-slate-300'} ${
          chooses && chosen !== null ? 'bg-green-50' : ''
        }`}
        onChange={(e) => {
          onChange({ giver_name: e.target.value, member_id: null, household_id: null })
          setOpen(true)
          setActive(0)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (!showList) return
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault()
            const step = e.key === 'ArrowDown' ? 1 : -1
            setActive((i) => (i + step + matches.length) % matches.length)
          } else if (e.key === 'Enter') {
            e.preventDefault()
            e.stopPropagation()
            choose(matches[Math.min(active, matches.length - 1)])
          } else if (e.key === 'Escape') {
            setOpen(false)
          }
        }}
      />
      {showList && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-10 mt-1 max-h-60 w-72 overflow-auto rounded border border-slate-200 bg-white text-sm shadow-lg"
        >
          {matches.map((g, i) => (
            <li
              key={`${g.giver_type}-${g.id}`}
              role="option"
              aria-selected={i === active}
              className={`cursor-pointer px-2 py-1 ${i === active ? 'bg-brand-100' : ''}`}
              // mousedown, not click: the input's blur would close the list first.
              onMouseDown={(e) => {
                e.preventDefault()
                choose(g)
              }}
            >
              {g.name}
              {g.detail && <span className="ml-2 text-xs text-slate-500">{g.detail}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
