import { useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { TextField } from '../../components/ui/TextField'
import { useMemberSearch, type MembershipStatus } from './api'

export interface ChosenMember {
  id: number
  name: string
  member_no: string
}

/**
 * Type two letters of a name, number or phone; pick a member from the list. Only members
 * with one of `statuses` are offered (active members by default).
 */
export function MemberPicker({
  label,
  value,
  onChange,
  error,
  statuses = ['ACTIVE'],
  hint,
}: {
  label: string
  value: ChosenMember | null
  onChange: (member: ChosenMember | null) => void
  error?: string
  statuses?: MembershipStatus[]
  hint?: string
}) {
  const { t } = useTranslation()
  const listId = useId()
  const [text, setText] = useState('')
  const [query, setQuery] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), 250)
    return () => clearTimeout(timer)
  }, [text])
  const found = useMemberSearch(query, statuses)

  if (value) {
    return (
      <div>
        <p className="text-sm font-medium text-slate-700">{label}</p>
        <p className="mt-1 flex items-center gap-3 text-sm">
          <span>
            {value.name} <span className="font-mono text-slate-500">{value.member_no}</span>
          </span>
          <button
            type="button"
            className="text-brand-700 text-xs underline"
            onClick={() => onChange(null)}
          >
            {t('memberPicker.change')}
          </button>
        </p>
      </div>
    )
  }
  return (
    <div>
      <TextField
        label={label}
        hint={hint ?? t('leadership.searchHint')}
        value={text}
        error={error}
        autoComplete="off"
        aria-controls={listId}
        onChange={(e) => setText(e.target.value)}
      />
      {query.length >= 2 && (
        <ul id={listId} aria-label={t('memberPicker.matches')} className="mt-1 space-y-1">
          {found.data?.items.map((m) => (
            <li key={m.id}>
              <button
                type="button"
                className="w-full rounded border border-slate-200 px-3 py-1.5 text-left text-sm hover:bg-slate-50"
                onClick={() => onChange({ id: m.id, name: m.full_name, member_no: m.member_no })}
              >
                {m.full_name}{' '}
                <span className="font-mono text-xs text-slate-500">{m.member_no}</span>
              </button>
            </li>
          ))}
          {found.data?.items.length === 0 && (
            <li className="text-sm text-slate-500">{t('memberPicker.none')}</li>
          )}
        </ul>
      )}
    </div>
  )
}
