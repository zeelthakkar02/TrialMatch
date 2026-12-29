import { Link, NavLink, Outlet } from 'react-router'
import { useLogout, useUser } from '../features/auth/useAuth'
import { Alert } from './Alert'
import { Button } from './Button'
import { Logo } from './Logo'

const navLink = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 font-medium outline-brand hover:bg-mist ${isActive ? 'text-brand' : 'text-muted'}`

/** The header around every logged-in page. */
export function AppLayout() {
  const { data: user } = useUser()
  const logout = useLogout()

  return (
    <>
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-6 py-3">
          <Link to="/" className="rounded-lg outline-offset-4 outline-brand">
            <Logo />
          </Link>
          <nav className="order-last -mx-3 flex w-full gap-1 sm:order-none sm:mx-0 sm:mr-auto sm:w-auto">
            <NavLink to="/" end className={navLink}>
              Search
            </NavLink>
            <NavLink to="/runs" className={navLink}>
              Test runs
            </NavLink>
          </nav>
          <div className="flex min-w-0 items-center gap-4">
            <span className="hidden truncate text-muted sm:block">{user?.email}</span>
            <Button variant="quiet" className="shrink-0" disabled={logout.isPending} onClick={() => logout.mutate()}>
              Log out
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-6 py-10">
        {logout.error && <Alert className="mb-6">You’re still logged in. {logout.error.message}</Alert>}
        <Outlet />
      </main>
    </>
  )
}
