/** Searching ClinicalTrials.gov through our API. */

import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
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

type TrialResults = { total: number | null; trials: Trial[]; next_page_token: string | null }

export function useCities() {
  return useQuery({
    queryKey: ['trials', 'cities'],
    queryFn: () => api<string[]>('/trials/cities'),
    staleTime: Infinity,
  })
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
    staleTime: 600_000, // the API keeps its answers for the same 10 minutes
    refetchOnWindowFocus: false,
    retry: false, // the API already retries. The page has a "Try again" button.
  })
}
