import type { Trial } from './useTrials'

/** ["PHASE2", "PHASE3"] → "Phase 2/3". Many trials, such as those of a device, have no phase. */
function formatPhases(phases: string[]) {
  if (phases.includes('EARLY_PHASE1')) return 'Early phase 1'
  const numbers = phases.filter((phase) => phase.startsWith('PHASE')).map((phase) => phase.slice(5))
  return numbers.length ? `Phase ${numbers.join('/')}` : null
}

function formatAges(min: string | null, max: string | null) {
  if (min && max) return `Ages ${min.toLowerCase()} to ${max.toLowerCase()}`
  if (min) return `Ages ${min.toLowerCase()} and older`
  if (max) return `Ages up to ${max.toLowerCase()}`
  return 'Any age'
}

const sexes: Record<string, string> = { ALL: 'Any sex', FEMALE: 'Female', MALE: 'Male' }

type Facts = Pick<Trial, 'phases' | 'min_age' | 'max_age' | 'sex' | 'sponsor'>

export function formatFacts(trial: Facts) {
  return [
    formatPhases(trial.phases),
    formatAges(trial.min_age, trial.max_age),
    trial.sex && sexes[trial.sex],
    trial.sponsor,
  ]
    .filter(Boolean)
    .join(' · ')
}

/** "ACTIVE_NOT_RECRUITING" → "Active not recruiting" */
export function formatCode(code: string) {
  const words = code.replaceAll('_', ' ').toLowerCase()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** The API sends "2026-04-20" or only "2026-04". Read as local time, so the day can't shift. */
export function formatDate(date: string) {
  const [year, month, day] = date.split('-').map(Number)
  return new Date(year, month - 1, day || 1).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'long',
    ...(day && { day: 'numeric' }),
  })
}
