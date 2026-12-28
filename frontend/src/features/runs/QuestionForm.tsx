import { useState } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import type { Question } from './useRunEvents'
import { useAnswerRun } from './useRuns'

/** Shown while a run is paused. It disappears when the run reports that it continues. */
export function QuestionForm({ runId, questions }: { runId: string; questions: Question[] }) {
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const answer = useAnswerRun(runId)
  const sent = answer.isPending || answer.isSuccess

  return (
    <form
      className="mt-6 space-y-5 rounded-xl border border-amber-300 bg-amber-50 p-5"
      onSubmit={(event) => {
        event.preventDefault()
        answer.mutate(answers)
      }}
    >
      {questions.map(({ id, text, options }) => (
        <fieldset key={id} disabled={sent}>
          <legend className="font-semibold">{text}</legend>
          <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1">
            {options.map((option) => (
              <label key={option} className="flex min-h-11 items-center gap-2">
                <input
                  type="radio"
                  required
                  name={id}
                  value={option}
                  checked={answers[id] === option}
                  onChange={() => setAnswers({ ...answers, [id]: option })}
                  className="size-5 accent-brand"
                />
                {option}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      {answer.error && <Alert>{answer.error.message}</Alert>}
      <Button type="submit" disabled={sent}>
        {sent ? 'Sending…' : 'Continue'}
      </Button>
    </form>
  )
}
