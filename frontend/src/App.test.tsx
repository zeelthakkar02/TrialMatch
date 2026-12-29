import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from './App'

const maria = { id: '1', email: 'maria@example.com', created_at: '2026-01-01T00:00:00Z' }
const loggedOut = { status: 401, body: { error: { code: 'UNAUTHORIZED', message: 'Please log in.' } } }

type Reply = { status: number; body?: unknown }
let replies: Record<string, Reply>
const fetchMock = vi.fn(async (url: string, _options?: RequestInit) => {
  const reply = replies[url.replace('/api/v1/auth/', '')]
  return new Response(reply.body ? JSON.stringify(reply.body) : null, { status: reply.status })
})

beforeEach(() => {
  replies = { me: loggedOut, '/api/v1/trials/cities': { status: 200, body: [] } }
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(cleanup)

function open(path: string) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

async function submit(user: ReturnType<typeof open>, button: string, password: string) {
  await user.type(await screen.findByLabelText('Email'), maria.email)
  await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: button }))
}

test('a stranger is sent to login, and logging in opens the search page', async () => {
  replies.login = { status: 200, body: maria }
  const user = open('/')
  await submit(user, 'Log in', 'correct horse battery')

  await screen.findByRole('heading', { name: 'Find a clinical trial' })
  const [, options] = fetchMock.mock.calls.find(([url]) => url.endsWith('/login'))!
  expect(JSON.parse(options!.body as string)).toEqual({
    email: maria.email,
    password: 'correct horse battery',
  })
})

test('a wrong password shows the message from the API', async () => {
  const message = "That email or password isn't right."
  replies.login = { status: 401, body: { error: { code: 'INVALID_CREDENTIALS', message } } }
  const user = open('/login')
  await submit(user, 'Log in', 'wrong')
  expect((await screen.findByRole('alert')).textContent).toBe(message)
})

test('a short password is caught before anything is sent', async () => {
  const user = open('/register')
  await submit(user, 'Create account', 'short')
  await screen.findByText('Use at least 10 characters.')
  expect(fetchMock.mock.calls.some(([url]) => url.endsWith('/register'))).toBe(false)
})

test('logging out returns to the login page', async () => {
  replies.me = { status: 200, body: maria }
  replies.logout = { status: 204 }
  const user = open('/')
  await user.click(await screen.findByRole('button', { name: 'Log out' }))
  await screen.findByRole('heading', { name: 'Log in' })
})

test('a broken API shows an error with a retry, not the login page', async () => {
  replies.me = { status: 500 }
  const user = open('/')
  await screen.findByRole('alert')
  replies.me = { status: 200, body: maria }
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  await screen.findByRole('heading', { name: 'Find a clinical trial' })
})
