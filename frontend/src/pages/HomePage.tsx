import { Button } from '../components/Button'
import { Logo } from '../components/Logo'
import { useLogout, useUser } from '../features/auth/useAuth'

export function HomePage() {
  const { data: user } = useUser()
  const logout = useLogout()

  return (
    <>
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-6 py-3">
          <Logo />
          <div className="flex min-w-0 items-center gap-4">
            <span className="hidden truncate text-muted sm:block">{user?.email}</span>
            <Button variant="quiet" className="shrink-0" disabled={logout.isPending} onClick={() => logout.mutate()}>
              Log out
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-12">
        {logout.error && (
          <p role="alert" className="mb-6 rounded-lg bg-red-50 px-3 py-2.5 text-danger">
            You’re still logged in. {logout.error.message}
          </p>
        )}
        <h1 className="text-3xl font-bold tracking-tight">Your trial searches</h1>
        <p className="mt-3 text-muted">
          No searches yet. Matching a patient to trials is the next part we’re building.
        </p>
      </main>
    </>
  )
}
