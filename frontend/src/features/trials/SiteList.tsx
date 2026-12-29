import { useState } from 'react'
import { Button } from '../../components/Button'
import { TextField } from '../../components/TextField'
import type { TrialDetail } from './useTrials'

const FIRST = 10

/** Some trials have over 1,000 sites, so show a few and let people look for their city. */
export function SiteList({ sites }: { sites: TrialDetail['sites'] }) {
  const [filter, setFilter] = useState('')
  const [showAll, setShowAll] = useState(false)
  const words = filter.trim().toLowerCase()
  const found = sites.filter((site) => `${site.facility ?? ''} ${site.place}`.toLowerCase().includes(words))
  const shown = showAll ? found : found.slice(0, FIRST)

  if (sites.length === 0) return <p className="text-muted">No sites are listed.</p>
  return (
    <>
      {sites.length > FIRST && (
        <div className="mb-4 max-w-sm">
          <TextField label="Find a site" placeholder="City, state or hospital" value={filter} onChange={(event) => setFilter(event.target.value)} />
        </div>
      )}
      {found.length === 0 ? (
        <p role="status" className="text-muted">No site matches “{filter.trim()}”.</p>
      ) : (
        <ul className="divide-y divide-line rounded-xl border border-line bg-white">
          {shown.map((site, index) => (
            <li key={index} className="flex flex-wrap items-center justify-between gap-x-4 px-5 py-3">
              <span>
                <span className="font-medium">{site.facility ?? 'Site'}</span>
                {site.place && <span className="text-muted"> · {site.place}</span>}
              </span>
              <span className={`text-sm ${site.recruiting ? 'font-medium text-brand' : 'text-muted'}`}>
                {site.recruiting ? 'Recruiting' : 'Not recruiting'}
              </span>
            </li>
          ))}
        </ul>
      )}
      {found.length > shown.length && (
        <Button variant="quiet" className="mt-4" onClick={() => setShowAll(true)}>
          Show all {found.length.toLocaleString()} sites
        </Button>
      )}
    </>
  )
}
