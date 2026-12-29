import { ExternalLink, MapPin } from 'lucide-react'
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

export function TrialCard({ trial }: { trial: Trial }) {
  const site = trial.nearest_site
  const facts = [
    formatPhases(trial.phases),
    formatAges(trial.min_age, trial.max_age),
    trial.sex && sexes[trial.sex],
    trial.sponsor,
  ].filter(Boolean)

  return (
    <li className="px-5 py-5">
      <h3 className="text-lg leading-snug font-semibold">
        <a
          href={`https://clinicaltrials.gov/study/${trial.nct_id}`}
          target="_blank"
          rel="noreferrer"
          className="text-brand underline-offset-4 outline-brand hover:underline"
        >
          {trial.title}
          <ExternalLink className="ml-1.5 inline size-4 align-baseline" role="img" aria-label="(opens ClinicalTrials.gov)" />
        </a>
      </h3>
      <p className="mt-1.5 text-sm text-muted">{facts.join(' · ')}</p>
      {trial.summary && <p className="mt-3 line-clamp-3 max-w-prose">{trial.summary}</p>}
      <p className="mt-3 flex items-start gap-1.5 text-sm font-medium">
        <MapPin className="mt-0.5 size-4 shrink-0 text-brand" aria-hidden />
        <span>
          {site
            ? `Nearest recruiting site: ${[site.facility, site.place].filter(Boolean).join(', ')} (${site.distance_miles} mi)`
            : `${trial.recruiting_sites} recruiting ${trial.recruiting_sites === 1 ? 'site' : 'sites'}`}
        </span>
      </p>
    </li>
  )
}
