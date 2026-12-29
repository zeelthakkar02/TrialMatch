import { useId, type ComponentProps } from 'react'

type Props = ComponentProps<'select'> & { label: string }

/** A labelled dropdown that looks like TextField. */
export function SelectField({ label, children, ...props }: Props) {
  const id = useId()
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block font-medium">
        {label}
      </label>
      <select
        id={id}
        className="h-11 w-full rounded-lg border border-field bg-white px-2.5 text-base outline-brand focus-visible:outline-2 disabled:cursor-not-allowed disabled:opacity-60"
        {...props}
      >
        {children}
      </select>
    </div>
  )
}
