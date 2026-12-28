/** Turns the list of events into what the page shows. */

import type { Question, RunEvent } from './useRunEvents'
import type { RunStatus } from './useRuns'

const STEPS = [
  { id: 'read_note', label: 'Read the patient note' },
  { id: 'find_trials', label: 'Find trials' },
  { id: 'ask_question', label: 'Ask about missing details' },
  { id: 'write_report', label: 'Write the report' },
]

export type StepState = 'waiting' | 'running' | 'paused' | 'done' | 'stopped'
export type Step = { id: string; label: string; state: StepState; seconds?: number }

type Progress = { status: RunStatus; percent: number; steps: Step[]; questions: Question[] }

function getStatus(last: RunEvent | undefined): RunStatus {
  if (!last) return 'queued'
  switch (last.type) {
    case 'awaiting_input':
    case 'completed':
    case 'failed':
    case 'cancelled':
      return last.type
    default:
      return 'running'
  }
}

export function getProgress(events: RunEvent[]): Progress {
  const last = events.at(-1)
  const status = getStatus(last)

  const steps = STEPS.map(({ id, label }): Step => {
    const ofStep = events.filter((event) => event.payload.step === id)
    // The last start, because a step starts again if the worker restarts.
    const started = ofStep.findLast((event) => event.type === 'step_started')
    const completed = ofStep.find((event) => event.type === 'step_completed')
    if (started && completed) {
      const seconds = (Date.parse(completed.created_at) - Date.parse(started.created_at)) / 1000
      return { id, label, state: 'done', seconds }
    }
    if (!started) return { id, label, state: 'waiting' }
    if (status === 'awaiting_input') return { id, label, state: 'paused' }
    return { id, label, state: status === 'failed' || status === 'cancelled' ? 'stopped' : 'running' }
  })

  const done = steps.filter((step) => step.state === 'done').length
  return {
    status,
    steps,
    percent: status === 'completed' ? 100 : Math.round((100 * done) / STEPS.length),
    questions: (status === 'awaiting_input' && last?.payload.questions) || [],
  }
}
