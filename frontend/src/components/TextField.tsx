import { useId, type ComponentProps, type ReactNode } from 'react'

type Props = ComponentProps<'input'> & {
  label: string
  hint?: string
  error?: string
  action?: ReactNode
}

/** A labelled input. Screen readers announce the hint or error along with it. */
export function TextField({ label, hint, error, action, ...props }: Props) {
  const id = useId()
  const note = error ?? hint
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between">
        <label htmlFor={id} className="font-medium">
          {label}
        </label>
        {action}
      </div>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={note ? `${id}-note` : undefined}
        className="h-11 w-full rounded-lg border border-field bg-white px-3 text-base outline-brand focus-visible:outline-2 aria-invalid:border-danger"
        {...props}
      />
      {note && (
        <p id={`${id}-note`} className={`mt-1.5 text-sm ${error ? 'text-danger' : 'text-muted'}`}>
          {note}
        </p>
      )}
    </div>
  )
}
