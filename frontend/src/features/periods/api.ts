// Month close (step 11, BR-PRD-01/02).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../../api/client'

export type Period = Schemas['PeriodOut']

/** The treasurer closes, the administrator reopens; finance readers can look. */
export const PERIOD_READERS = ['periods.close', 'periods.reopen', 'reports.financial'] as const

export function usePeriods(year: number) {
  return useQuery({
    queryKey: ['periods', year],
    queryFn: () => unwrap(api.GET('/api/v1/periods', { params: { query: { year } } })),
  })
}

function usePeriodChange<T>(call: (body: T) => Promise<Period>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: call,
    onSuccess: () => client.invalidateQueries({ queryKey: ['periods'] }),
  })
}

export function useClosePeriod() {
  return usePeriodChange(({ year, month }: { year: number; month: number }) =>
    unwrap(api.POST('/api/v1/periods/{year}/{month}/close', { params: { path: { year, month } } })),
  )
}

export function useReopenPeriod() {
  return usePeriodChange(
    ({ year, month, reason }: { year: number; month: number; reason: string }) =>
      unwrap(
        api.POST('/api/v1/periods/{year}/{month}/reopen', {
          params: { path: { year, month } },
          body: { reason },
        }),
      ),
  )
}
