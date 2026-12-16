import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDateTime } from '../../lib/format'
import { useMarkAllRead, useMarkRead, useNotifications, type Notification } from './api'

/** Arifa: what the scheduled jobs found for this user, newest first. */
export function NotificationsPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const list = useNotifications()
  const markAll = useMarkAllRead()
  const items = list.data?.items ?? []
  const unread = list.data?.unread ?? 0

  return (
    <>
      <PageHeader
        title={t('notifications.title')}
        subtitle={t('notifications.explain')}
        actions={
          unread > 0 && (
            <Button
              variant="secondary"
              disabled={markAll.isPending}
              onClick={() => markAll.mutate()}
            >
              {t('notifications.readAll')}
            </Button>
          )
        }
      />
      {list.isError && <Alert tone="error">{errorMessage(list.error)}</Alert>}
      {markAll.isError && <Alert tone="error">{errorMessage(markAll.error)}</Alert>}
      {list.isPending && <p className="text-sm text-slate-600">{t('common.loading')}</p>}
      {list.data && items.length === 0 && (
        <p className="text-sm text-slate-600">{t('notifications.none')}</p>
      )}
      {items.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
          {items.map((n) => (
            <Item key={n.id} note={n} />
          ))}
        </ul>
      )}
    </>
  )
}

function Item({ note }: { note: Notification }) {
  const { t } = useTranslation()
  const markRead = useMarkRead()
  const unread = note.read_at === null
  const open = () => {
    if (unread) markRead.mutate(note.id)
  }
  return (
    <li
      className={`flex flex-wrap items-start justify-between gap-2 px-4 py-3 ${unread ? 'bg-brand-50' : ''}`}
    >
      <div>
        {note.link ? (
          <Link
            to={note.link}
            onClick={open}
            className={`text-brand-700 hover:underline ${unread ? 'font-semibold' : ''}`}
          >
            {note.title}
          </Link>
        ) : (
          <p className={unread ? 'font-semibold' : ''}>{note.title}</p>
        )}
        {note.body && <p className="text-sm text-slate-600">{note.body}</p>}
        <p className="text-xs text-slate-500">{formatDateTime(note.created_at)}</p>
      </div>
      {unread && (
        <Button variant="secondary" disabled={markRead.isPending} onClick={open}>
          {t('notifications.markRead')}
        </Button>
      )}
    </li>
  )
}
