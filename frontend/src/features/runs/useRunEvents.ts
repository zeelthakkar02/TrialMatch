/** Live progress of one run, received over Server-Sent Events. */

import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

export type Question = { id: string; text: string; options: string[] }

export type RunEvent = {
  seq: number
  type:
    | 'started'
    | 'resumed'
    | 'step_started'
    | 'step_completed'
    | 'awaiting_input'
    | 'answered'
    | 'completed'
    | 'failed'
    | 'cancelled'
  payload: { step?: string; message?: string; questions?: Question[] }
  created_at: string
}

const RETRY_MS = 3000
const SILENCE_MS = 12_000 // the server sends a ping every 5 seconds

export function useRunEvents(runId: string) {
  const queryClient = useQueryClient()
  const [events, setEvents] = useState<RunEvent[]>([])
  const [reconnecting, setReconnecting] = useState(false)

  useEffect(() => {
    let source: EventSource
    let retry: ReturnType<typeof setTimeout>
    let silence: ReturnType<typeof setTimeout>

    function connect() {
      source = new EventSource(`/api/v1/runs/${runId}/events`)
      source.onopen = heardFromServer
      source.addEventListener('ping', heardFromServer)

      source.onmessage = (message) => {
        heardFromServer()
        const event = JSON.parse(message.data) as RunEvent
        // After a reconnect the server may send events again. Keep each number once.
        setEvents((seen) => (event.seq > (seen.at(-1)?.seq ?? 0) ? [...seen, event] : seen))
        if (event.type === 'completed' || event.type === 'failed' || event.type === 'cancelled') {
          stop() // otherwise the browser would reconnect to a finished run
          void queryClient.invalidateQueries({ queryKey: ['runs'] })
        }
      }

      source.onerror = () => {
        setReconnecting(true)
        // After a dropped connection the browser retries by itself, with Last-Event-ID.
        // After an error reply (the API is restarting, say) it gives up, so we retry.
        if (source.readyState === EventSource.CLOSED) {
          stop()
          retry = setTimeout(connect, RETRY_MS)
          void queryClient.invalidateQueries({ queryKey: ['me'] }) // or are we logged out?
        }
      }
      waitForNextSign()
    }

    function heardFromServer() {
      setReconnecting(false)
      waitForNextSign()
    }

    // A connection can die without any error, for example when a laptop sleeps.
    function waitForNextSign() {
      clearTimeout(silence)
      silence = setTimeout(() => {
        setReconnecting(true)
        source.close()
        connect()
      }, SILENCE_MS)
    }

    function stop() {
      clearTimeout(retry)
      clearTimeout(silence)
      source.close()
    }

    connect()
    return stop
  }, [runId, queryClient])

  return { events, reconnecting }
}
