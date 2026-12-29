import { Check, Info, X } from 'lucide-react'
import type { RuleGroup } from './useTrials'

const kinds = {
  inclusion: { title: 'Who can join', Icon: Check, style: 'bg-brand' },
  exclusion: { title: 'Who can’t join', Icon: X, style: 'bg-danger' },
  other: { title: 'About these rules', Icon: Info, style: 'bg-muted' },
}
const indents = ['', 'ml-5', 'ml-10', 'ml-15']
const isPlainHeading = (heading: string) => /^(details|(in|ex)clusion criteria)$/i.test(heading)

/** The groups stay in the researchers' order, because some trials have separate rules for
 *  several groups of people. */
export function RuleList({ groups }: { groups: RuleGroup[] }) {
  return groups.map((group, index) => {
    const { title, Icon, style } = kinds[group.kind]
    return (
      <section key={index} className="rounded-xl border border-line bg-white p-5">
        <h3 className="flex items-center gap-2.5 text-lg font-bold">
          <Icon className={`size-6 shrink-0 rounded-full p-1 text-white ${style}`} aria-hidden />
          {title}
        </h3>
        {!isPlainHeading(group.heading) && <p className="mt-2 font-medium">{group.heading}</p>}
        <ul className="mt-3 space-y-2.5">
          {group.rules.map((rule, position) => (
            <li key={position} className={`max-w-prose ${indents[rule.level]}`}>
              {rule.text}
            </li>
          ))}
        </ul>
      </section>
    )
  })
}
