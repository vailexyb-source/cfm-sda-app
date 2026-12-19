import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { useMemberOptions, type MembershipStatus } from './api'

export interface ChosenMember {
  id: number
  name: string
  member_no: string
}

/**
 * A searchable drop-down of members (WAI-ARIA combobox): open it to see members, type part
 * of a name, a phone number or a member number to narrow the list, then pick with the
 * mouse or the arrow keys and Enter. Only members with one of `statuses` are offered.
 */
export function MemberPicker({
  label,
  value,
  onChange,
  statuses = ['ACTIVE'],
  placeholder,
  hint,
  error,
}: {
  label: string
  value: ChosenMember | null
  onChange: (member: ChosenMember | null) => void
  statuses?: MembershipStatus[]
  placeholder?: string
  hint?: string
  error?: string
}) {
  const { t } = useTranslation()
  const id = useId()
  const listId = `${id}-list`
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const rootRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)

  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), 250)
    return () => clearTimeout(timer)
  }, [text])

  // Close when the user clicks or tabs anywhere outside.
  useEffect(() => {
    if (!open) return
    function away(event: MouseEvent | FocusEvent) {
      if (!rootRef.current?.contains(event.target as Node)) close()
    }
    document.addEventListener('mousedown', away)
    document.addEventListener('focusin', away)
    return () => {
      document.removeEventListener('mousedown', away)
      document.removeEventListener('focusin', away)
    }
  }, [open])

  const found = useMemberOptions(query, statuses, open)
  const items = found.data?.items ?? []
  const searching = found.isFetching || text.trim() !== query

  function close() {
    setOpen(false)
    setText('')
    setQuery('')
    setActive(0)
  }

  function pick(index: number) {
    const m = items[index]
    if (!m) return
    onChange({ id: m.id, name: m.full_name, member_no: m.member_no })
    close()
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    switch (event.key) {
      case 'ArrowDown':
        event.preventDefault()
        if (!open) setOpen(true)
        else setActive((i) => Math.min(i + 1, items.length - 1))
        break
      case 'ArrowUp':
        event.preventDefault()
        setActive((i) => Math.max(i - 1, 0))
        break
      case 'Enter':
        if (open) {
          event.preventDefault()
          pick(active)
        }
        break
      case 'Escape':
        if (open) {
          event.preventDefault()
          event.stopPropagation()
          close()
        }
        break
    }
  }

  const shown = open ? text : (value?.name ?? '')
  const activeId = open && items[active] ? `${id}-opt-${items[active].id}` : undefined

  return (
    <div ref={rootRef} className="relative">
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <div className="relative mt-1">
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="currentColor"
          className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400"
        >
          <path
            fillRule="evenodd"
            d="M9 3.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11ZM2 9a7 7 0 1 1 12.45 4.39l3.08 3.08a.75.75 0 1 1-1.06 1.06l-3.08-3.08A7 7 0 0 1 2 9Z"
            clipRule="evenodd"
          />
        </svg>
        <input
          ref={inputRef}
          id={id}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={activeId}
          aria-invalid={error ? true : undefined}
          aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
          autoComplete="off"
          value={shown}
          placeholder={value && open ? value.name : (placeholder ?? t('memberPicker.placeholder'))}
          onClick={() => setOpen(true)}
          onChange={(e) => {
            setText(e.target.value)
            setActive(0)
            setOpen(true)
          }}
          onKeyDown={onKeyDown}
          className={`focus:border-brand-600 focus:ring-brand-600 block w-full rounded-md border bg-white py-2 pl-9 text-sm shadow-sm focus:ring-1 focus:outline-none ${
            value ? 'pr-28' : 'pr-9'
          } ${error ? 'border-red-500' : 'border-slate-300'}`}
        />
        <div className="absolute inset-y-0 right-2 flex items-center gap-1">
          {value && !open && (
            <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-600">
              {value.member_no}
            </span>
          )}
          {value ? (
            <button
              type="button"
              aria-label={t('memberPicker.clear')}
              title={t('memberPicker.clear')}
              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              onClick={() => {
                onChange(null)
                close()
                inputRef.current?.focus()
              }}
            >
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
              </svg>
            </button>
          ) : (
            <svg
              aria-hidden="true"
              viewBox="0 0 20 20"
              fill="currentColor"
              className={`pointer-events-none mr-1 h-4 w-4 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
            >
              <path
                fillRule="evenodd"
                d="M5.22 8.22a.75.75 0 0 1 1.06 0L10 11.94l3.72-3.72a.75.75 0 1 1 1.06 1.06l-4.25 4.25a.75.75 0 0 1-1.06 0L5.22 9.28a.75.75 0 0 1 0-1.06Z"
                clipRule="evenodd"
              />
            </svg>
          )}
        </div>
        {open && (
          <div className="absolute top-full z-30 mt-1 w-full min-w-72 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
            <ul
              id={listId}
              role="listbox"
              aria-label={t('memberPicker.matches')}
              className="max-h-72 overflow-y-auto py-1"
            >
              {items.map((m, i) => (
                <li
                  key={m.id}
                  id={`${id}-opt-${m.id}`}
                  role="option"
                  aria-selected={value?.id === m.id}
                  onMouseEnter={() => setActive(i)}
                  // mousedown, so the input keeps focus and the list does not close first
                  onMouseDown={(e) => {
                    e.preventDefault()
                    pick(i)
                  }}
                  className={`flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm ${
                    i === active ? 'bg-brand-50 text-brand-900' : 'text-slate-800'
                  }`}
                >
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{m.full_name}</span>
                    {m.phone && (
                      <span className="block truncate text-xs text-slate-500">{m.phone}</span>
                    )}
                  </span>
                  <span className="shrink-0 font-mono text-xs text-slate-500">{m.member_no}</span>
                </li>
              ))}
            </ul>
            {items.length === 0 && (
              <p className="px-3 py-3 text-sm text-slate-500">
                {searching || found.isPending ? t('common.loading') : t('memberPicker.none')}
              </p>
            )}
            <p className="border-t border-slate-100 bg-slate-50 px-3 py-1.5 text-xs text-slate-500">
              {t('memberPicker.searchBy')}
            </p>
          </div>
        )}
      </div>
      {hint && (
        <p id={hintId} className="mt-1 text-xs text-slate-500">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="mt-1 text-xs text-red-700">
          {error}
        </p>
      )}
    </div>
  )
}
