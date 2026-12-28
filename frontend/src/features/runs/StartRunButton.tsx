import { useNavigate } from 'react-router'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { useStartRun } from './useRuns'

export function StartRunButton() {
  const navigate = useNavigate()
  const start = useStartRun()
  return (
    <div className="space-y-3">
      <Button
        disabled={start.isPending}
        onClick={() => start.mutate(undefined, { onSuccess: (run) => navigate(`/runs/${run.id}`) })}
      >
        {start.isPending ? 'Starting…' : 'Start a test run'}
      </Button>
      {start.error && <Alert>{start.error.message}</Alert>}
    </div>
  )
}
