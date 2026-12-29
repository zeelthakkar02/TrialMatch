/** Searching ClinicalTrials.gov through our API. */

import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../lib/api'

export type TrialSearch = {
  condition: string
  age?: number
  sex?: 'FEMALE' | 'MALE'
  city?: string
  radius_miles?: number
}

export type Trial = {
  nct_id: string
  title: string
  summary: string | null
  conditions: string[]
  phases: string[]
  sponsor: string | null
  sex: string | null
  min_age: string | null
  max_age: string | null
  recruiting_sites: number
  nearest_site: { facility: string | null; place: string; distance_miles: number } | null
}

export type RuleGroup = {
  kind: 'inclusion' | 'exclusion' | 'other'
  heading: string
  rules: { text: string; level: number }[]
}

export type TrialDetail = Omit<Trial, 'recruiting_sites' | 'nearest_site'> & {
  healthy_volunteers: boolean | null
  status: string | null
  participants: number | null
  start_date: string | null
  completion_date: string | null
  last_update: string | null
  fetched_at: string
  rule_groups: RuleGroup[]
  treatments: { type: string | null; name: string; description: string | null }[]
  contacts: { name: string | null; phone: string | null; email: string | null }[]
  sites: { facility: string | null; place: string; recruiting: boolean }[]
}

type TrialResults = { total: number | null; trials: Trial[]; next_page_token: string | null }

export function useCities() {
  return useQuery({
    queryKey: ['trials', 'cities'],
    queryFn: () => api<string[]>('/trials/cities'),
    staleTime: Infinity,
  })
}

export function useTrial(id: string) {
  return useQuery({
    queryKey: ['trials', 'detail', id],
    queryFn: () => api<TrialDetail>(`/trials/${id}`),
    staleTime: 600_000,
    retry: false, // the API already retries
  })
}

const CURRENT_SEARCH = ['trials', 'current-search']

/** The last search, so it is still there after reading a trial. It is only kept in memory:
 *  never in the address, and logging out forgets it like everything else in this cache. */
export function useCurrentSearch() {
  const queryClient = useQueryClient()
  const { data } = useQuery<TrialSearch | null>({
    queryKey: CURRENT_SEARCH,
    queryFn: () => null,
    enabled: false,
    initialData: null,
    gcTime: Infinity,
  })
  return [data, (search: TrialSearch) => queryClient.setQueryData(CURRENT_SEARCH, search)] as const
}

/** Nothing is sent until there is a search. Only the first page has the total. Each "show more" adds the next page. */
export function useTrialSearch(search: TrialSearch | null) {
  return useInfiniteQuery({
    queryKey: ['trials', 'search', search],
    queryFn: ({ pageParam }) =>
      api<TrialResults>('/trials/search', { method: 'POST', body: { ...search, page_token: pageParam } }),
    initialPageParam: null as string | null,
    // The API offers one more page even when it would be empty, so count what we have.
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((count, page) => count + page.trials.length, 0)
      return shown < (pages[0].total ?? 0) ? last.next_page_token : null
    },
    enabled: search !== null,
    gcTime: 1_800_000, // long enough to read a trial and come back
    staleTime: 600_000, // the API keeps its answers for the same 10 minutes
    refetchOnWindowFocus: false,
    retry: false, // the API already retries. The page has a "Try again" button.
  })
}
