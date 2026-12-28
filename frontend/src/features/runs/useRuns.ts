/** Reading and starting runs. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'
import { api } from '../../lib/api'

export type RunStatus = 'queued' | 'running' | 'completed' | 'failed'

export type Run = {
  id: string
  status: RunStatus
  progress_pct: number
  error_message: string | null
  created_at: string
}

export const isActive = (status: RunStatus) => status === 'queued' || status === 'running'

export function useRuns() {
  return useQuery({
    queryKey: ['runs'],
    queryFn: () => api<Run[]>('/runs'),
    // The list only needs to be roughly current. The run page has the live stream.
    refetchInterval: (query) => (query.state.data?.some((run) => isActive(run.status)) ? 3000 : false),
  })
}

export function useRun(id: string) {
  return useQuery({ queryKey: ['runs', id], queryFn: () => api<Run>(`/runs/${id}`) })
}

export function useStartRun() {
  const queryClient = useQueryClient()
  // Kept until a start succeeds. If the reply gets lost and the user clicks again,
  // the same key returns the run that already exists instead of starting a second one.
  const key = useRef(crypto.randomUUID())
  return useMutation({
    mutationFn: () => api<Run>('/runs', { method: 'POST', headers: { 'Idempotency-Key': key.current } }),
    onSuccess: (run) => {
      key.current = crypto.randomUUID()
      queryClient.setQueryData(['runs', run.id], run)
      void queryClient.invalidateQueries({ queryKey: ['runs'], exact: true })
    },
  })
}
