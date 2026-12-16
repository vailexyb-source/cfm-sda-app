import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useNotifications } from './api'

/** "Arifa (2)" in the header. Says nothing while loading or if the list cannot be read. */
export function NotificationsLink() {
  const { t } = useTranslation()
  const unread = useNotifications().data?.unread ?? 0
  return (
    <Link to="/notifications" className="text-brand-700 hover:underline">
      {t('notifications.title')}
      {unread > 0 && (
        <span
          className="ml-1 rounded-full bg-red-600 px-1.5 py-0.5 text-xs font-semibold text-white"
          aria-label={t('notifications.unread', { count: unread })}
        >
          {unread}
        </span>
      )}
    </Link>
  )
}
