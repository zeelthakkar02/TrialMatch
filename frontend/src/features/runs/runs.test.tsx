import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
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
  expect(percent()).toBe('25')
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
  expect(percent()).toBe('25')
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

const question = { id: 'heart_failure', text: 'Heart failure?', options: ['Yes', 'No'] }
const asked = (): RunEvent => ({ ...event('awaiting_input'), payload: { questions: [question] } })

test('a paused run shows its question, sends the answer and continues', async () => {
  const source = await openRunPage()
  send(source, event('started'), event('step_started', 'ask_question'), asked())
  screen.getByText('Needs your answer')

  const fetchMock = vi.fn(async (_url: string, _options?: RequestInit) => new Response('{}', { status: 202 }))
  vi.stubGlobal('fetch', fetchMock)
  fireEvent.click(screen.getByLabelText('No'))
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Continue' })))
  const [url, options] = fetchMock.mock.calls[0]
  expect(url).toBe('/api/v1/runs/run-1/resume')
  expect(JSON.parse(options!.body as string)).toEqual({ answers: { heart_failure: 'No' } })

  send(source, event('answered'))
  expect(screen.queryByText('Heart failure?')).toBeNull()
  screen.getByText('Running')
})

test('a run can be cancelled until it has ended', async () => {
  const source = await openRunPage()
  const message = 'This run has already finished.'
  const refusal = async () => new Response(JSON.stringify({ error: { message } }), { status: 409 })
  vi.stubGlobal('fetch', refusal)
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Cancel run' })))
  expect((await screen.findByRole('alert')).textContent).toBe(message)

  send(source, event('started'), event('step_started', 'read_note'), event('cancelled'))
  screen.getByText('Cancelled')
  screen.getByRole('img', { name: 'Stopped' })
  expect(screen.queryByRole('button', { name: 'Cancel run' })).toBeNull()
  expect(source.readyState).toBe(FakeEventSource.CLOSED)
})

test('a step that restarted counts once and is timed from its last start', () => {
  const { percent, steps } = getProgress([
    event('started'),
    event('step_started', 'read_note', 0),
    event('resumed'),
    event('step_started', 'read_note', 10),
    event('step_completed', 'read_note', 13),
  ])
  expect(percent).toBe(25)
  expect(steps[0]).toMatchObject({ state: 'done', seconds: 3 })
})

test('a failed run shows which step stopped', () => {
  const { status, steps } = getProgress([event('started'), event('step_started', 'read_note'), event('failed')])
  expect(status).toBe('failed')
  expect(steps.map((step) => step.state)).toEqual(['stopped', 'waiting', 'waiting', 'waiting'])
})
