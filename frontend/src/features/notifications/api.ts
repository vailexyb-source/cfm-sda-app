// Notifications (step 24): the signed-in user's own, e.g. assets about to expire.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Notification = Schemas['NotificationOut']

const KEY = ['notifications']
/** The jobs run once a day; checking every few minutes is plenty. */
const REFRESH_MS = 5 * 60 * 1000

export function useNotifications(enabled = true) {
  return useQuery({
    queryKey: KEY,
    queryFn: () => unwrap(api.GET('/api/v1/notifications', { params: { query: { limit: 50 } } })),
    refetchInterval: REFRESH_MS,
    enabled,
  })
}

export function useMarkRead() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      unwrap(
        api.POST('/api/v1/notifications/{notification_id}/read', {
          params: { path: { notification_id: id } },
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: KEY }),
  })
}

export function useMarkAllRead() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      await unwrap(api.POST('/api/v1/notifications/read-all'))
    },
    onSuccess: () => client.invalidateQueries({ queryKey: KEY }),
  })
}
