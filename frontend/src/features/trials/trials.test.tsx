import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { SearchPage } from '../../pages/SearchPage'
import type { Trial } from './useTrials'

const trial: Trial = {
  nct_id: 'NCT00000001',
  title: 'A diabetes study',
  summary: 'Compares two medicines.',
  conditions: ['Type 2 Diabetes'],
  phases: ['PHASE2', 'PHASE3'],
  sponsor: 'Example University',
  sex: 'ALL',
  min_age: '18 Years',
  max_age: null,
  recruiting_sites: 2,
  nearest_site: { facility: 'Oakland Clinic', place: 'Oakland, California', distance_miles: 8 },
}
const page = (trials: Trial[], total: number | null = trials.length, next: string | null = null) => ({
  status: 200,
  body: { total, trials, next_page_token: next },
})
const unavailable = { status: 503, body: { error: { code: 'TRIALS_UNAVAILABLE', message: 'Not answering.' } } }

let replies: { status: number; body: unknown }[]
let searches: unknown[]
beforeEach(() => {
  searches = []
  vi.stubGlobal('fetch', async (url: string, options?: RequestInit) => {
    if (url.endsWith('/cities')) return new Response(JSON.stringify(['San Francisco, CA']))
    searches.push(JSON.parse(options!.body as string))
    const { status, body } = replies.shift()!
    return new Response(JSON.stringify(body), { status })
  })
})
afterEach(cleanup)

function openPage() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SearchPage />
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

const clickSearch = (user: ReturnType<typeof openPage>) =>
  user.click(screen.getByRole('button', { name: 'Search trials' }))

test('the form is sent as a search, and the trials are shown', async () => {
  replies = [page([trial])]
  const user = openPage()
  await user.type(screen.getByLabelText('Condition'), 'type 2 diabetes')
  await user.type(screen.getByLabelText('Age'), '58')
  await user.selectOptions(screen.getByLabelText('Sex'), 'Female')
  await screen.findByRole('option', { name: 'San Francisco, CA' })
  await user.selectOptions(screen.getByLabelText('Near'), 'San Francisco, CA')
  await user.selectOptions(screen.getByLabelText('Within'), '100 miles')
  await clickSearch(user)

  await screen.findByRole('heading', { name: '1 recruiting trial' })
  expect(searches).toEqual([
    {
      condition: 'type 2 diabetes',
      age: 58,
      sex: 'FEMALE',
      city: 'San Francisco, CA',
      radius_miles: 100,
      page_token: null,
    },
  ])
  const link = screen.getByRole('link', { name: /A diabetes study/ })
  expect(link.getAttribute('href')).toBe('https://clinicaltrials.gov/study/NCT00000001')
  screen.getByText('Phase 2/3 · Ages 18 years and older · Any sex · Example University')
  screen.getByText('Nearest recruiting site: Oakland Clinic, Oakland, California (8 mi)')
})

test('empty details are left out of the search', async () => {
  replies = [page([])]
  const user = openPage()
  await user.type(screen.getByLabelText('Condition'), 'asthma')
  await clickSearch(user)
  await screen.findByText(/No recruiting trials found/)
  expect(searches).toEqual([{ condition: 'asthma', page_token: null }])
})

test('mistakes are caught before anything is sent', async () => {
  const user = openPage()
  await user.type(screen.getByLabelText('Age'), '200')
  await clickSearch(user)
  await screen.findByText('Enter a condition, like type 2 diabetes.')
  screen.getByText('Enter an age from 0 to 120.')
  expect(searches).toEqual([])
})

test('"show more" adds the next page, and a failure can be tried again', async () => {
  const second = { ...trial, nct_id: 'NCT00000002', title: 'Another study' }
  replies = [unavailable, page([trial], 2, 'page-2'), unavailable, page([second], null, 'empty-page')]
  const user = openPage()
  await user.type(screen.getByLabelText('Condition'), 'asthma')
  await clickSearch(user)
  await user.click(await screen.findByRole('button', { name: 'Try again' }))

  await user.click(await screen.findByRole('button', { name: 'Show more trials' }))
  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  await screen.findByText('Another study')
  screen.getByText('A diabetes study')
  screen.getByRole('heading', { name: '2 recruiting trials' })
  expect(searches.at(-1)).toEqual({ condition: 'asthma', page_token: 'page-2' })
  expect(screen.queryByRole('button', { name: 'Show more trials' })).toBeNull()
})
