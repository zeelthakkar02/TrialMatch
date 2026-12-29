import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router'
import { Alert } from '../components/Alert'
import { StartRunButton } from '../features/runs/StartRunButton'
import { StatusBadge } from '../features/runs/StatusBadge'
import { useRuns } from '../features/runs/useRuns'

const formatTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function RunsPage() {
  const { data: runs, error } = useRuns()

  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Test runs</h1>
      <p className="mt-2 mb-6 max-w-prose text-muted">
        Test runs go through timed steps and ask you one question. They will become the step that checks a patient against each trial.
      </p>
      <StartRunButton />

      <div className="mt-10">
        {error && <Alert>{error.message}</Alert>}
        {!runs && !error && <p role="status" className="text-muted">Loading…</p>}
        {runs?.length === 0 && <p className="text-muted">No runs yet. Start one to see it here.</p>}
        {runs && runs.length > 0 && (
          <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-white">
            {runs.map((run) => (
              <li key={run.id}>
                <Link
                  to={`/runs/${run.id}`}
                  className="flex items-center gap-4 px-4 py-3.5 -outline-offset-2 outline-brand hover:bg-mist"
                >
                  <span className="grow text-sm font-medium sm:text-base">{formatTime.format(new Date(run.created_at))}</span>
                  <StatusBadge status={run.status} />
                  <ChevronRight className="size-5 text-muted" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  )
}
