import { Check, CircleHelp, X } from 'lucide-react'

const verdicts = {
  met: { label: 'Met', Icon: Check, style: 'bg-emerald-300 text-emerald-950' },
  unknown: { label: 'Unknown', Icon: CircleHelp, style: 'bg-amber-300 text-amber-950' },
  failed: { label: 'Not met', Icon: X, style: 'bg-rose-300 text-rose-950' },
}

const rules: { rule: string; evidence: string; verdict: keyof typeof verdicts }[] = [
  { rule: 'Age 18 to 75', evidence: '“58-year-old woman”', verdict: 'met' },
  { rule: 'HER2-positive breast cancer', evidence: '“stage III HER2+ breast cancer”', verdict: 'met' },
  { rule: 'No earlier chemotherapy', evidence: '“finished docetaxel and carboplatin”', verdict: 'failed' },
  { rule: 'No history of heart failure', evidence: 'Not mentioned. Ask the doctor.', verdict: 'unknown' },
]

/** Shows what TrialMatch does, using an invented patient. */
export function ExampleMatch() {
  return (
    <figure>
      <ul className="divide-y divide-white/15 border-y border-white/15">
        {rules.map(({ rule, evidence, verdict }) => {
          const { label, Icon, style } = verdicts[verdict]
          return (
            <li key={rule} className="flex items-center justify-between gap-4 py-4">
              <div>
                <p className="font-semibold">{rule}</p>
                <p className="mt-0.5 text-white/75">{evidence}</p>
              </div>
              <span className={`flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-sm font-semibold ${style}`}>
                <Icon className="size-4" aria-hidden />
                {label}
              </span>
            </li>
          )
        })}
      </ul>
      <figcaption className="mt-4 text-sm text-white/75">
        Example with an invented patient and trial rules.
      </figcaption>
    </figure>
  )
}
