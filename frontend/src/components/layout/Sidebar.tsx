import { ChevronDown, Church, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react'
import { type FocusEvent, type MouseEvent, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, useLocation } from 'react-router'

import { useAuth } from '../../auth/context'
import { isCurrent, type NavGroup, type NavItem, visibleNav } from './navigation'

/** localStorage keys for how this device last left the menu. Not sensitive. */
const OPEN_GROUPS_KEY = 'cfm.sidebar.groups'
export const COLLAPSED_KEY = 'cfm.sidebar.collapsed'

const DESKTOP = '(min-width: 768px)'
const RAIL_WIDTH = 64

function readOpenGroups(): string[] {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(OPEN_GROUPS_KEY) ?? '[]')
    return Array.isArray(stored) ? stored.filter((id): id is string => typeof id === 'string') : []
  } catch {
    return []
  }
}

/** True from tablet width up, where the menu sits beside the page instead of over it. */
function useIsDesktop(): boolean {
  const supported = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
  const [desktop, setDesktop] = useState(() => !supported || window.matchMedia(DESKTOP).matches)
  useEffect(() => {
    if (!supported) return
    const query = window.matchMedia(DESKTOP)
    const onChange = () => setDesktop(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [supported])
  return desktop
}

const focusRing =
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white/80'

const rowBase = `flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${focusRing}`

function rowTone(active: boolean): string {
  return active
    ? 'bg-white/15 font-medium text-white'
    : 'text-brand-100/80 hover:bg-white/10 hover:text-white'
}

interface Floating {
  id: string
  top: number
}

/**
 * The main menu. Wide, related pages sit in groups that open and close; narrow (a rail of
 * icons), a group's pages open in a panel beside it. On phones it slides in over the page.
 */
export function Sidebar({
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  onCloseMobile,
}: {
  collapsed: boolean
  onToggleCollapsed: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
}) {
  const { t } = useTranslation()
  const { state } = useAuth()
  const me = state.status === 'signedIn' ? state.me : null
  const { pathname } = useLocation()
  const desktop = useIsDesktop()
  const rail = collapsed && desktop

  const entries = useMemo(() => (me ? visibleNav(me) : []), [me])
  const activeGroup = entries.find(
    (entry): entry is NavGroup =>
      entry.kind === 'group' && entry.items.some((item) => isCurrent(item.to, pathname)),
  )?.id

  const [openGroups, setOpenGroups] = useState<string[]>(readOpenGroups)
  const [flyout, setFlyout] = useState<Floating | null>(null)
  const [tip, setTip] = useState<{ label: string; top: number } | null>(null)
  const flyoutRef = useRef<HTMLDivElement>(null)
  const flyoutButtons = useRef(new Map<string, HTMLButtonElement>())

  // The group holding the current page opens by itself, so the page is always in view.
  // Done while rendering, when the page moves to another group, rather than in an effect.
  const [shownGroup, setShownGroup] = useState<string | undefined>(undefined)
  if (activeGroup !== shownGroup) {
    setShownGroup(activeGroup)
    if (activeGroup && !openGroups.includes(activeGroup))
      setOpenGroups([...openGroups, activeGroup])
  }

  useEffect(() => {
    localStorage.setItem(OPEN_GROUPS_KEY, JSON.stringify(openGroups))
  }, [openGroups])

  // Escape closes the rail's panel or the phone drawer; a click elsewhere closes the panel.
  useEffect(() => {
    if (!flyout && !mobileOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      if (flyout) {
        flyoutButtons.current.get(flyout.id)?.focus()
        setFlyout(null)
      } else onCloseMobile()
    }
    const onPointer = (event: globalThis.MouseEvent) => {
      const target = event.target as Node
      if (!flyout || flyoutRef.current?.contains(target)) return
      if (flyoutButtons.current.get(flyout.id)?.contains(target)) return
      setFlyout(null)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onPointer)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onPointer)
    }
  }, [flyout, mobileOpen, onCloseMobile])

  const toggleGroup = (id: string) =>
    setOpenGroups((open) => (open.includes(id) ? open.filter((g) => g !== id) : [...open, id]))

  const afterNavigate = () => {
    setFlyout(null)
    setTip(null)
    onCloseMobile()
  }

  /** Hover and focus labels for the icon rail, where the words are hidden. */
  const railTip = (label: string) =>
    rail
      ? {
          onMouseEnter: (event: MouseEvent<HTMLElement>) => showTip(label, event.currentTarget),
          onFocus: (event: FocusEvent<HTMLElement>) => showTip(label, event.currentTarget),
          onMouseLeave: () => setTip(null),
          onBlur: () => setTip(null),
        }
      : {}
  const showTip = (label: string, element: HTMLElement) => {
    const box = element.getBoundingClientRect()
    setTip({ label, top: box.top + box.height / 2 })
  }

  const openFlyout = (group: NavGroup, button: HTMLButtonElement) => {
    setTip(null)
    setFlyout((current) =>
      current?.id === group.id ? null : { id: group.id, top: button.getBoundingClientRect().top },
    )
  }

  const subLink = (item: NavItem, inPanel = false) => (
    <li key={item.to}>
      <NavLink
        to={item.to}
        onClick={afterNavigate}
        className={({ isActive }) =>
          inPanel
            ? `focus-visible:outline-brand-600 block rounded-md px-3 py-2 text-sm transition-colors focus-visible:outline-2 ${
                isActive
                  ? 'bg-brand-50 text-brand-700 font-medium'
                  : 'text-slate-700 hover:bg-slate-100'
              }`
            : `relative block rounded-md px-3 py-1.5 text-sm transition-colors ${focusRing} ${
                isActive
                  ? 'bg-white/15 font-medium text-white before:absolute before:inset-y-1.5 before:-left-[13px] before:w-0.5 before:rounded-full before:bg-white'
                  : 'text-brand-100/75 hover:bg-white/10 hover:text-white'
              }`
        }
      >
        {t(item.label)}
      </NavLink>
    </li>
  )

  const flyoutGroup = flyout
    ? entries.find((entry): entry is NavGroup => entry.kind === 'group' && entry.id === flyout.id)
    : undefined

  return (
    <>
      {mobileOpen && !desktop && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 backdrop-blur-[1px]"
          aria-hidden="true"
          onClick={onCloseMobile}
        />
      )}
      <aside
        id="app-sidebar"
        inert={!desktop && !mobileOpen}
        className={`bg-brand-900 fixed inset-y-0 left-0 z-40 flex w-72 shrink-0 flex-col text-white shadow-xl transition-[translate,width] duration-200 ease-out md:sticky md:top-0 md:h-screen md:translate-x-0 md:shadow-none ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        } ${rail ? 'md:w-16' : 'md:w-64'}`}
      >
        <div
          className={`flex h-14 shrink-0 items-center gap-3 ${rail ? 'justify-center' : 'px-4'}`}
        >
          <span className="bg-brand-600 grid size-8 shrink-0 place-items-center rounded-lg">
            <Church className="size-4.5" aria-hidden="true" />
          </span>
          {!rail && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm leading-tight font-semibold">{t('app.name')}</p>
              <p className="text-brand-100/70 truncate text-xs">{t('app.church')}</p>
            </div>
          )}
          {!desktop && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label={t('nav.close')}
              className={`text-brand-100 rounded-md p-1.5 hover:bg-white/10 ${focusRing}`}
            >
              <X className="size-5" aria-hidden="true" />
            </button>
          )}
        </div>

        <nav
          id="app-nav"
          aria-label={t('nav.main')}
          className={`flex-1 space-y-1 overflow-y-auto py-3 ${rail ? 'px-2' : 'px-3'}`}
        >
          {entries.map((entry) => {
            const Icon = entry.icon
            const label = t(entry.label)
            if (entry.kind === 'link') {
              return (
                <NavLink
                  key={entry.to}
                  to={entry.to}
                  end={entry.to === '/'}
                  onClick={afterNavigate}
                  aria-label={rail ? label : undefined}
                  className={({ isActive }) =>
                    `${rowBase} ${rowTone(isActive)} ${rail ? 'justify-center px-0' : ''}`
                  }
                  {...railTip(label)}
                >
                  <Icon className="size-4.5 shrink-0" aria-hidden="true" />
                  {!rail && <span className="truncate">{label}</span>}
                </NavLink>
              )
            }

            const holdsPage = entry.id === activeGroup
            if (rail) {
              return (
                <button
                  key={entry.id}
                  ref={(button) => {
                    if (button) flyoutButtons.current.set(entry.id, button)
                    else flyoutButtons.current.delete(entry.id)
                  }}
                  type="button"
                  aria-label={label}
                  aria-haspopup="true"
                  aria-expanded={flyout?.id === entry.id}
                  onClick={(event) => openFlyout(entry, event.currentTarget)}
                  className={`${rowBase} justify-center px-0 ${rowTone(holdsPage || flyout?.id === entry.id)}`}
                  {...railTip(label)}
                >
                  <Icon className="size-4.5 shrink-0" aria-hidden="true" />
                </button>
              )
            }

            const open = openGroups.includes(entry.id)
            const listId = `nav-group-${entry.id}`
            return (
              <div key={entry.id} className="pt-1">
                <button
                  type="button"
                  aria-expanded={open}
                  aria-controls={listId}
                  onClick={() => toggleGroup(entry.id)}
                  className={`${rowBase} ${
                    holdsPage && !open
                      ? 'bg-white/10 text-white'
                      : 'text-brand-100/80 hover:bg-white/10 hover:text-white'
                  }`}
                >
                  <Icon className="size-4.5 shrink-0" aria-hidden="true" />
                  <span className="flex-1 truncate text-left">{label}</span>
                  <ChevronDown
                    className={`size-4 shrink-0 opacity-70 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
                    aria-hidden="true"
                  />
                </button>
                {open && (
                  <ul
                    id={listId}
                    className="mt-1 ml-[1.375rem] space-y-0.5 border-l border-white/15 pl-3"
                  >
                    {entry.items.map((item) => subLink(item))}
                  </ul>
                )}
              </div>
            )
          })}
        </nav>

        {desktop && (
          <div className={`shrink-0 border-t border-white/10 p-2 ${rail ? '' : 'px-3'}`}>
            <button
              type="button"
              onClick={() => {
                setFlyout(null)
                setTip(null)
                onToggleCollapsed()
              }}
              aria-controls="app-nav"
              aria-expanded={!collapsed}
              aria-label={rail ? t('nav.expand') : undefined}
              className={`${rowBase} text-brand-100/80 hover:bg-white/10 hover:text-white ${rail ? 'justify-center px-0' : ''}`}
              {...railTip(t('nav.expand'))}
            >
              {rail ? (
                <PanelLeftOpen className="size-4.5" aria-hidden="true" />
              ) : (
                <>
                  <PanelLeftClose className="size-4.5" aria-hidden="true" />
                  <span>{t('nav.collapse')}</span>
                </>
              )}
            </button>
          </div>
        )}
      </aside>

      {rail && tip && !flyout && (
        <div
          role="tooltip"
          className="pointer-events-none fixed z-50 -translate-y-1/2 rounded-md bg-slate-900 px-2.5 py-1.5 text-xs font-medium whitespace-nowrap text-white shadow-lg"
          style={{ top: tip.top, left: RAIL_WIDTH + 8 }}
        >
          {tip.label}
        </div>
      )}

      {rail && flyoutGroup && flyout && (
        <div
          ref={flyoutRef}
          className="fixed z-50 w-60 rounded-xl border border-slate-200 bg-white p-2 shadow-xl"
          style={{ top: Math.min(flyout.top, window.innerHeight - 320), left: RAIL_WIDTH + 8 }}
        >
          <p className="px-3 pt-1 pb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">
            {t(flyoutGroup.label)}
          </p>
          <ul className="max-h-72 space-y-0.5 overflow-y-auto">
            {flyoutGroup.items.map((item) => subLink(item, true))}
          </ul>
        </div>
      )}
    </>
  )
}
