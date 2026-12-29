import { useState } from 'react'
import { Alert } from '../components/Alert'
import { Button } from '../components/Button'
import { SearchForm } from '../features/trials/SearchForm'
import { TrialCard } from '../features/trials/TrialCard'
import { useTrialSearch, type TrialSearch } from '../features/trials/useTrials'

export function SearchPage() {
  const [search, setSearch] = useState<TrialSearch | null>(null)
  const { data, error, isFetching, hasNextPage, fetchNextPage, refetch } = useTrialSearch(search)
  const trials = data?.pages.flatMap((page) => page.trials) ?? []
  const total = data?.pages[0].total ?? 0

  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Find a clinical trial</h1>
      <p className="mt-2 mb-6 max-w-prose text-muted">
        Search trials on ClinicalTrials.gov that are recruiting now. Only the condition is required.
      </p>
      <SearchForm searching={isFetching && !data} onSearch={setSearch} />

      <section aria-label="Results" className="mt-10">
        <div role="status">
          {isFetching && !data && <p className="text-muted">Searching ClinicalTrials.gov…</p>}
          {data && total === 0 && (
            <p className="text-muted">
              No recruiting trials found. Check the spelling, use a more general condition, or search a larger area.
            </p>
          )}
          {total > 0 && (
            <h2 className="text-xl font-bold">
              {total.toLocaleString()} recruiting {total === 1 ? 'trial' : 'trials'}
            </h2>
          )}
        </div>
        {total > 0 && (
          <>
            <p className="mt-1 max-w-prose text-muted">
              Filtered by the details you entered. Each trial has more rules about who can join.
            </p>
            <ul className="mt-4 divide-y divide-line rounded-xl border border-line bg-white">
              {trials.map((trial) => (
                <TrialCard key={trial.nct_id} trial={trial} />
              ))}
            </ul>
          </>
        )}
        {error && (
          <div className="mt-4 space-y-3">
            <Alert>{error.message}</Alert>
            <Button variant="quiet" disabled={isFetching} onClick={() => (data ? fetchNextPage() : refetch())}>
              Try again
            </Button>
          </div>
        )}
        {hasNextPage && !error && (
          <Button variant="quiet" className="mt-4" disabled={isFetching} onClick={() => fetchNextPage()}>
            {isFetching ? 'Loading…' : 'Show more trials'}
          </Button>
        )}
      </section>
    </>
  )
}
