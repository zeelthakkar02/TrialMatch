import { Navigate, Outlet, useLocation } from 'react-router'
import { Button } from '../../components/Button'
import { useUser } from './useAuth'

/** Wraps pages that need a login. This is for convenience: the real protection is in the API. */
export function RequireUser() {
  const location = useLocation()
  const { data: user, isPending, error, refetch } = useUser()

  if (isPending) {
    return (
      <p role="status" className="grid min-h-dvh place-items-center text-muted">
        Loading…
      </p>
    )
  }
  if (user) return <Outlet />
  if (error) {
    return (
      <main className="grid min-h-dvh place-content-center justify-items-center gap-4 px-6 text-center">
        <p role="alert">{error.message}</p>
        <Button onClick={() => void refetch()}>Try again</Button>
      </main>
    )
  }
  return <Navigate to="/login" state={{ from: location.pathname }} replace />
}
