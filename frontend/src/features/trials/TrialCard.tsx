import { MapPin } from 'lucide-react'
import { Link } from 'react-router'
import { formatFacts } from './format'
import type { Trial } from './useTrials'

export function TrialCard({ trial }: { trial: Trial }) {
  const site = trial.nearest_site

  return (
    <li className="px-5 py-5">
      <h3 className="text-lg leading-snug font-semibold">
        <Link to={`/trials/${trial.nct_id}`} className="text-brand underline-offset-4 outline-brand hover:underline">
          {trial.title}
        </Link>
      </h3>
      <p className="mt-1.5 text-sm text-muted">{formatFacts(trial)}</p>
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
