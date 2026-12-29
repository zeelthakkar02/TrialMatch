import { ArrowLeft, ExternalLink } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { Alert } from '../components/Alert'
import { Button } from '../components/Button'
import { formatCode, formatDate, formatFacts } from '../features/trials/format'
import { RuleList } from '../features/trials/RuleList'
import { SiteList } from '../features/trials/SiteList'
import { useTrial, type TrialDetail } from '../features/trials/useTrials'
import { ApiError } from '../lib/api'

export function TrialPage() {
  const { trialId = '' } = useParams()
  const { data: trial, error, isFetching, refetch } = useTrial(trialId)
  useEffect(() => {
    window.scrollTo(0, 0) // the search page may have been scrolled down
  }, [trialId])

  return (
    <>
      <Link to="/" className="inline-flex items-center gap-1.5 font-medium text-brand hover:underline">
        <ArrowLeft className="size-4" aria-hidden /> Back to search
      </Link>
      <div className="mt-6">
        {trial ? (
          <Trial trial={trial} />
        ) : error ? (
          <div className="space-y-3">
            <Alert>{error.message}</Alert>
            {/* Trying again can't help if the trial doesn't exist. */}
            {!(error instanceof ApiError && [404, 422].includes(error.status)) && (
              <Button variant="quiet" disabled={isFetching} onClick={() => refetch()}>
                Try again
              </Button>
            )}
          </div>
        ) : (
          <p role="status" className="text-muted">Loading the trial…</p>
        )}
      </div>
    </>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-10">
      <h2 className="mb-4 text-xl font-bold">{title}</h2>
      {children}
    </section>
  )
}

function Trial({ trial }: { trial: TrialDetail }) {
  const recruiting = trial.status === 'RECRUITING'
  const dates = [
    trial.start_date && `Start: ${formatDate(trial.start_date)}`,
    trial.completion_date && `End: ${formatDate(trial.completion_date)}`,
    trial.participants && `${trial.participants.toLocaleString()} participants`,
  ].filter(Boolean)

  return (
    <>
      <h1 className="text-2xl leading-tight font-bold tracking-tight text-balance sm:text-3xl">{trial.title}</h1>
      <p className="mt-3 text-muted">{formatFacts(trial)}</p>
      {dates.length > 0 && <p className="mt-1 text-muted">{dates.join(' · ')}</p>}
      {!recruiting && trial.status && (
        <p className="mt-4 rounded-lg bg-amber-100 px-3 py-2.5 text-amber-950">
          This trial isn’t recruiting now. Status: {formatCode(trial.status)}.
        </p>
      )}

      {trial.summary && (
        <Section title="About this trial">
          <p className="max-w-prose whitespace-pre-line">{trial.summary}</p>
        </Section>
      )}

      <Section title="Rules for joining">
        {trial.healthy_volunteers && <p className="mb-4">Healthy volunteers can join.</p>}
        <div className="space-y-4">
          {trial.rule_groups.length ? (
            <RuleList groups={trial.rule_groups} />
          ) : (
            <p className="text-muted">No rules are listed.</p>
          )}
        </div>
      </Section>

      {trial.treatments.length > 0 && (
        <Section title="What is being tested">
          <ul className="max-w-prose space-y-4">
            {trial.treatments.map((treatment, index) => (
              <li key={index}>
                <span className="font-semibold">{treatment.name}</span>
                {treatment.type && <span className="text-muted"> · {formatCode(treatment.type)}</span>}
                {treatment.description && <p className="mt-0.5 whitespace-pre-line">{treatment.description}</p>}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {trial.contacts.length > 0 && (
        <Section title="Contact">
          <ul className="space-y-3">
            {trial.contacts.map((contact, index) => (
              <li key={index}>
                {contact.name && <p className="font-medium">{contact.name}</p>}
                <p className="flex flex-wrap gap-x-4">
                  {contact.phone && <a className="text-brand hover:underline" href={`tel:${contact.phone}`}>{contact.phone}</a>}
                  {contact.email && <a className="break-all text-brand hover:underline" href={`mailto:${contact.email}`}>{contact.email}</a>}
                </p>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Sites">
        <SiteList sites={trial.sites} />
      </Section>

      <p className="mt-10 border-t border-line pt-5 text-sm text-muted">
        <a
          href={`https://clinicaltrials.gov/study/${trial.nct_id}`}
          target="_blank"
          rel="noreferrer"
          className="font-medium text-brand hover:underline"
        >
          {trial.nct_id} on ClinicalTrials.gov
          <ExternalLink className="ml-1 inline size-3.5 align-baseline" role="img" aria-label="(opens in a new tab)" />
        </a>
        {trial.last_update && ` · Updated by the researchers ${formatDate(trial.last_update)}`}
        {` · Copied ${new Date(trial.fetched_at).toLocaleDateString(undefined, { dateStyle: 'long' })}`}
      </p>
    </>
  )
}
