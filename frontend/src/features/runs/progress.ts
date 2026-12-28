/** Turns the list of events into what the page shows. */

import type { RunEvent } from './useRunEvents'
import type { RunStatus } from './useRuns'

const STEPS = [
  { id: 'read_note', label: 'Read the patient note' },
  { id: 'find_trials', label: 'Find trials' },
  { id: 'write_report', label: 'Write the report' },
]

export type StepState = 'waiting' | 'running' | 'done' | 'stopped'
export type Step = { id: string; label: string; state: StepState; seconds?: number }

export function getProgress(events: RunEvent[]): { status: RunStatus; percent: number; steps: Step[] } {
  const last = events.at(-1)
  const status =
    last === undefined ? 'queued' : last.type === 'completed' || last.type === 'failed' ? last.type : 'running'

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
    return { id, label, state: status === 'failed' ? 'stopped' : 'running' }
  })

  const done = steps.filter((step) => step.state === 'done').length
  return { status, steps, percent: status === 'completed' ? 100 : Math.round((100 * done) / STEPS.length) }
}
