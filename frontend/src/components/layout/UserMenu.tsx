import { ChevronDown, KeyRound, LogOut, ShieldCheck } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { Schemas } from '../../api/client'

function initials(name: string): string {
  const words = name.split(/\s+/).filter(Boolean)
  return (
    words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.slice(0, 2)
  ).toUpperCase()
}

const itemClass =
  'flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm focus-visible:outline-2 focus-visible:outline-brand-600'
const plainItem = `${itemClass} text-slate-700 hover:bg-slate-100`

/** The signed-in person, with their account actions, in the top bar. */
export function UserMenu({ me, onSignOut }: { me: Schemas['MeOut']; onSignOut: () => void }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const panelId = useId()
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const onPointer = (event: MouseEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setOpen(false)
      button.current?.focus()
    }
    document.addEventListener('mousedown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const close = () => setOpen(false)

  return (
    <div ref={root} className="relative">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={t('nav.account', { name: me.full_name })}
        onClick={() => setOpen((value) => !value)}
        className="focus-visible:outline-brand-600 flex items-center gap-2 rounded-full py-1 pr-2 pl-1 hover:bg-slate-100 focus-visible:outline-2"
      >
        <span
          aria-hidden="true"
          className="bg-brand-700 grid size-8 place-items-center rounded-full text-xs font-semibold text-white"
        >
          {initials(me.full_name)}
        </span>
        <span className="hidden max-w-40 truncate text-sm font-medium text-slate-800 sm:block">
          {me.full_name}
        </span>
        <ChevronDown
          className={`size-4 text-slate-500 transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      {open && (
        <div
          id={panelId}
          className="absolute right-0 z-30 mt-2 w-64 rounded-xl border border-slate-200 bg-white p-2 shadow-xl"
        >
          <div className="mb-1 border-b border-slate-100 px-3 pt-1 pb-3">
            <p className="truncate text-sm font-semibold text-slate-900">{me.full_name}</p>
            <p className="truncate text-xs text-slate-500">{me.username}</p>
          </div>
          <Link to="/password" onClick={close} className={plainItem}>
            <KeyRound className="size-4 text-slate-500" aria-hidden="true" />
            {t('auth.changePassword')}
          </Link>
          {!me.mfa_enabled && (
            <Link to="/mfa-setup" onClick={close} className={plainItem}>
              <ShieldCheck className="size-4 text-amber-600" aria-hidden="true" />
              {t('mfa.turnOn')}
            </Link>
          )}
          <div className="my-1 border-t border-slate-100" />
          <button
            type="button"
            onClick={() => {
              close()
              onSignOut()
            }}
            className={`${itemClass} text-red-700 hover:bg-red-50`}
          >
            <LogOut className="size-4" aria-hidden="true" />
            {t('auth.signOut')}
          </button>
        </div>
      )}
    </div>
  )
}
