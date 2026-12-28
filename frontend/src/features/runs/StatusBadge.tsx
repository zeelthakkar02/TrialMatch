import type { RunStatus } from './useRuns'

const badges: Record<RunStatus, { label: string; style: string }> = {
  queued: { label: 'Waiting to start', style: 'bg-slate-200 text-slate-800' },
  running: { label: 'Running', style: 'bg-sky-100 text-sky-900' },
  completed: { label: 'Finished', style: 'bg-emerald-100 text-emerald-900' },
  failed: { label: 'Failed', style: 'bg-red-100 text-red-900' },
}

export function StatusBadge({ status }: { status: RunStatus }) {
  const { label, style } = badges[status]
  return <span className={`shrink-0 rounded-full px-2.5 py-1 text-sm font-semibold ${style}`}>{label}</span>
}
