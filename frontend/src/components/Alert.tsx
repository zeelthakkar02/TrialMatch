import type { ReactNode } from 'react'

export function Alert({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <p role="alert" className={`rounded-lg bg-red-50 px-3 py-2.5 text-danger ${className}`}>
      {children}
    </p>
  )
}
