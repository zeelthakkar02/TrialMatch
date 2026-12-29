import { ArrowLeft, Check, Circle, LoaderCircle, Pause, X } from 'lucide-react'
import { Link, useParams } from 'react-router'
import { Alert } from '../components/Alert'
import { Button } from '../components/Button'
import { getProgress, type StepState } from '../features/runs/progress'
import { QuestionForm } from '../features/runs/QuestionForm'
import { StartRunButton } from '../features/runs/StartRunButton'
import { StatusBadge } from '../features/runs/StatusBadge'
import { useRunEvents } from '../features/runs/useRunEvents'
import { isFinished, useCancelRun, useRun } from '../features/runs/useRuns'

export function RunPage() {
  const { runId = '' } = useParams()
  const { data: run, error } = useRun(runId)

  return (
    <>
      <Link to="/runs" className="inline-flex items-center gap-1.5 font-medium text-brand hover:underline">
        <ArrowLeft className="size-4" aria-hidden /> All test runs
      </Link>
      <div className="mt-6">
        {/* Connect only once we know this run exists and is ours. */}
        {run ? <LiveRun key={runId} runId={runId} /> : error ? <Alert>{error.message}</Alert> : <p role="status">Loading…</p>}
      </div>
    </>
  )
}

const icons: Record<StepState, { Icon: typeof Check; label: string; style: string }> = {
  waiting: { Icon: Circle, label: 'Not started', style: 'text-field' },
  running: { Icon: LoaderCircle, label: 'In progress', style: 'text-brand motion-safe:animate-spin' },
  paused: { Icon: Pause, label: 'Waiting for your answer', style: 'text-amber-700' },
  done: { Icon: Check, label: 'Done', style: 'rounded-full bg-brand p-1 text-white' },
  stopped: { Icon: X, label: 'Stopped', style: 'rounded-full bg-danger p-1 text-white' },
}

function LiveRun({ runId }: { runId: string }) {
  const { events, reconnecting } = useRunEvents(runId)
  const { status, percent, steps, questions } = getProgress(events)
  const cancel = useCancelRun(runId)
  const failure = events.find((event) => event.type === 'failed')

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-3xl font-bold tracking-tight">Test run</h1>
        <span role="status">
          <StatusBadge status={status} />
        </span>
        {!isFinished(status) && (
          <Button variant="quiet" className="ml-auto" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
            {cancel.isPending ? 'Cancelling…' : 'Cancel run'}
          </Button>
        )}
      </div>

      {cancel.error && !isFinished(status) && <Alert className="mt-6">{cancel.error.message}</Alert>}
      {reconnecting && (
        <p role="status" className="mt-6 rounded-lg bg-amber-100 px-3 py-2.5 text-amber-950">
          Connection lost. Reconnecting… The run continues without this page.
        </p>
      )}
      {failure && <Alert className="mt-6">{failure.payload.message}</Alert>}

      {questions.length > 0 && <QuestionForm runId={runId} questions={questions} />}

      <div className="mt-6 flex items-center gap-4">
        <div
          role="progressbar"
          aria-label="Run progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-2.5 grow overflow-hidden rounded-full bg-line"
        >
          <div className="h-full bg-brand transition-[width] duration-500" style={{ width: `${percent}%` }} />
        </div>
        <span className="w-12 text-right font-semibold tabular-nums">{percent}%</span>
      </div>

      <ol className="mt-6 divide-y divide-line rounded-xl border border-line bg-white">
        {steps.map((step) => {
          const { Icon, label, style } = icons[step.state]
          return (
            <li key={step.id} className="flex items-center gap-3 px-4 py-4">
              <Icon className={`size-6 shrink-0 ${style}`} aria-label={label} role="img" />
              <span className={step.state === 'waiting' ? 'text-muted' : 'font-medium'}>{step.label}</span>
              {step.seconds !== undefined && (
                <span className="ml-auto text-muted tabular-nums">{step.seconds.toFixed(1)} s</span>
              )}
            </li>
          )
        })}
      </ol>

      {isFinished(status) && (
        <div className="mt-6">
          <StartRunButton />
        </div>
      )}
    </>
  )
}
