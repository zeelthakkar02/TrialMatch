import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { RunPage } from '../../pages/RunPage'
import { getProgress } from './progress'
import type { RunEvent } from './useRunEvents'

/** Stands in for the browser's EventSource, so a test can decide what "arrives". */
class FakeEventSource {
  static readonly CLOSED = 2
  static opened: FakeEventSource[] = []
  readyState = 1
  onopen = () => {}
  onerror = () => {}
  onmessage = (_message: { data: string }) => {}
  onping = () => {}
  constructor() {
    FakeEventSource.opened.push(this)
  }
  addEventListener(_type: 'ping', listener: () => void) {
    this.onping = listener
  }
  close() {
    this.readyState = FakeEventSource.CLOSED
  }
}

let seq: number
function event(type: RunEvent['type'], step?: string, second = 0): RunEvent {
  return { seq: ++seq, type, payload: { step }, created_at: new Date(second * 1000).toISOString() }
}

beforeEach(() => {
  seq = 0
  FakeEventSource.opened = []
  vi.useFakeTimers({ shouldAdvanceTime: true })
  vi.stubGlobal('EventSource', FakeEventSource)
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ id: 'run-1', status: 'running' })))
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

async function openRunPage() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/runs/run-1']}>
        <Routes>
          <Route path="/runs/:runId" element={<RunPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  await screen.findByText('Waiting to start')
  return FakeEventSource.opened[0]
}

const send = (source: FakeEventSource, ...events: RunEvent[]) =>
  act(() => events.forEach((item) => source.onmessage({ data: JSON.stringify(item) })))
const percent = () => screen.getByRole('progressbar').getAttribute('aria-valuenow')

test('events move the page forward, and the connection closes at the end', async () => {
  const source = await openRunPage()
  send(source, event('started'), event('step_started', 'read_note'), event('step_completed', 'read_note'))
  expect(percent()).toBe('33')
  screen.getByText('Running')

  send(source, event('completed'))
  expect(percent()).toBe('100')
  screen.getByText('Finished')
  expect(source.readyState).toBe(FakeEventSource.CLOSED)
})

test('it reconnects after an error reply and ignores events it has already seen', async () => {
  const source = await openRunPage()
  const history = [event('started'), event('step_started', 'read_note'), event('step_completed', 'read_note')]
  send(source, ...history)

  act(() => {
    source.close()
    source.onerror()
  })
  screen.getByText(/Reconnecting/)

  await act(() => vi.advanceTimersByTimeAsync(3000))
  const second = FakeEventSource.opened[1]
  act(() => second.onopen())
  send(second, ...history) // sent again from the start
  expect(screen.queryByText(/Reconnecting/)).toBeNull()
  expect(percent()).toBe('33')
})

test('it reconnects when the connection goes silent, but not while pings arrive', async () => {
  const source = await openRunPage()
  await act(() => vi.advanceTimersByTimeAsync(10_000))
  act(() => source.onping())
  await act(() => vi.advanceTimersByTimeAsync(10_000))
  expect(FakeEventSource.opened).toHaveLength(1)

  await act(() => vi.advanceTimersByTimeAsync(3000))
  screen.getByText(/Reconnecting/)
  expect(source.readyState).toBe(FakeEventSource.CLOSED)
  expect(FakeEventSource.opened).toHaveLength(2)
})

test('a step that restarted counts once and is timed from its last start', () => {
  const { percent, steps } = getProgress([
    event('started'),
    event('step_started', 'read_note', 0),
    event('resumed'),
    event('step_started', 'read_note', 10),
    event('step_completed', 'read_note', 13),
  ])
  expect(percent).toBe(33)
  expect(steps[0]).toMatchObject({ state: 'done', seconds: 3 })
})

test('a failed run shows which step stopped', () => {
  const { status, steps } = getProgress([event('started'), event('step_started', 'read_note'), event('failed')])
  expect(status).toBe('failed')
  expect(steps.map((step) => step.state)).toEqual(['stopped', 'waiting', 'waiting'])
})
