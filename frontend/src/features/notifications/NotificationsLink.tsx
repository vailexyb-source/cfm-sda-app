import { Bell } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useNotifications } from './api'

/** The bell in the top bar, with the unread count. Says nothing while loading or if the list cannot be read. */
export function NotificationsLink() {
  const { t } = useTranslation()
  const unread = useNotifications().data?.unread ?? 0
  return (
    <Link
      to="/notifications"
      title={t('notifications.title')}
      className="focus-visible:outline-brand-600 relative grid size-9 place-items-center rounded-full text-slate-600 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2"
    >
      <Bell className="size-5" aria-hidden="true" />
      <span className="sr-only">{t('notifications.title')}</span>
      {unread > 0 && (
        <span
          className="absolute top-0.5 right-0.5 grid min-w-4.5 place-items-center rounded-full bg-red-600 px-1 text-[10px] leading-4.5 font-semibold text-white ring-2 ring-white"
          aria-label={t('notifications.unread', { count: unread })}
        >
          {unread > 99 ? '99+' : unread}
        </span>
      )}
    </Link>
  )
}
