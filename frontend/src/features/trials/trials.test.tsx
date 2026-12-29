import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { SearchPage } from '../../pages/SearchPage'
import { TrialPage } from '../../pages/TrialPage'
import type { Trial, TrialDetail } from './useTrials'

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
const detail: TrialDetail = {
  ...trial,
  healthy_volunteers: false,
  status: 'RECRUITING',
  participants: 120,
  start_date: '2026-01',
  completion_date: null,
  last_update: '2026-04-20',
  fetched_at: '2026-12-28T12:00:00Z',
  rule_groups: [
    { kind: 'inclusion', heading: 'Inclusion Criteria', rules: [{ text: 'HbA1c >7%', level: 0 }] },
    { kind: 'exclusion', heading: 'Exclusion Criteria (Part A)', rules: [{ text: 'Pregnancy', level: 0 }] },
  ],
  treatments: [{ type: 'DRUG', name: 'Metformin', description: null }],
  contacts: [{ name: 'Study desk', phone: '555-0100', email: null }],
  sites: Array.from({ length: 12 }, (_, n) => ({ facility: `Clinic ${n}`, place: n === 11 ? 'Boston' : 'Oakland', recruiting: n < 6 })),
}
const page = (trials: Trial[], total: number | null = trials.length, next: string | null = null) => ({
  status: 200,
  body: { total, trials, next_page_token: next },
})
const unavailable = { status: 503, body: { error: { code: 'TRIALS_UNAVAILABLE', message: 'Not answering.' } } }

let replies: { status: number; body: unknown }[]
let searches: unknown[]
let trialReply: { status: number; body: unknown }
beforeEach(() => {
  searches = []
  trialReply = { status: 200, body: detail }
  vi.stubGlobal('scrollTo', async () => {}) // browsers return a promise here
  vi.stubGlobal('fetch', async (url: string, options?: RequestInit) => {
    if (url.endsWith('/cities')) return new Response(JSON.stringify(['San Francisco, CA']))
    if (url.includes('/trials/NCT')) return new Response(JSON.stringify(trialReply.body), { status: trialReply.status })
    searches.push(JSON.parse(options!.body as string))
    const { status, body } = replies.shift()!
    return new Response(JSON.stringify(body), { status })
  })
})
afterEach(cleanup)

function openPage(path = '/') {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/trials/:trialId" element={<TrialPage />} />
        </Routes>
      </MemoryRouter>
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
  expect(link.getAttribute('href')).toBe('/trials/NCT00000001')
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

test('a trial shows its rules, and going back keeps the search', async () => {
  replies = [page([trial])]
  const user = openPage()
  await user.type(screen.getByLabelText('Condition'), 'asthma')
  await user.type(screen.getByLabelText('Age'), '58')
  await clickSearch(user)
  await user.click(await screen.findByRole('link', { name: 'A diabetes study' }))

  await screen.findByRole('heading', { name: 'Who can join' })
  screen.getByText('HbA1c >7%')
  screen.getByRole('heading', { name: 'Who can’t join' })
  screen.getByText('Exclusion Criteria (Part A)') // an unusual heading says who the rules are for
  expect(screen.queryByText('Inclusion Criteria')).toBeNull()
  screen.getByText(/Updated by the researchers April 20, 2026/)

  await user.click(screen.getByRole('link', { name: 'Back to search' }))
  await screen.findByRole('link', { name: 'A diabetes study' })
  expect((screen.getByLabelText('Condition') as HTMLInputElement).value).toBe('asthma')
  expect((screen.getByLabelText('Age') as HTMLInputElement).value).toBe('58')
  expect(searches).toHaveLength(1)
})

test('sites can be filtered or shown in full', async () => {
  const user = openPage('/trials/NCT00000001')
  await screen.findByText('Clinic 0')
  expect(screen.queryByText('Clinic 11')).toBeNull()
  await user.type(screen.getByLabelText('Find a site'), 'boston')
  screen.getByText('Clinic 11')
  await user.clear(screen.getByLabelText('Find a site'))
  await user.click(screen.getByRole('button', { name: 'Show all 12 sites' }))
  screen.getByText('Clinic 9')
})

test('a closed trial says so, and an unknown trial has no "try again"', async () => {
  trialReply = { status: 200, body: { ...detail, status: 'ACTIVE_NOT_RECRUITING' } }
  openPage('/trials/NCT00000001')
  await screen.findByText(/isn’t recruiting now. Status: Active not recruiting/)
  cleanup()

  trialReply = { status: 404, body: { error: { code: 'TRIAL_NOT_FOUND', message: 'No such trial.' } } }
  openPage('/trials/NCT00000001')
  await screen.findByText('No such trial.')
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
})
