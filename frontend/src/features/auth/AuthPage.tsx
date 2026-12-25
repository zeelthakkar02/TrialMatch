import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useLocation } from 'react-router'
import { z } from 'zod'
import { Button } from '../../components/Button'
import { Logo } from '../../components/Logo'
import { TextField } from '../../components/TextField'
import { ExampleMatch } from './ExampleMatch'
import { useSignIn, useUser, type Credentials } from './useAuth'

const email = z.email('Enter an email address, like name@example.com.')

// These checks help the user early. The API checks everything again, because it can't trust a browser.
const pages = {
  login: {
    title: 'Log in',
    submit: 'Log in',
    submitting: 'Logging in…',
    schema: z.object({ email, password: z.string().min(1, 'Enter your password.') }),
    passwordHint: undefined,
    autoComplete: 'current-password',
    other: { question: 'New to TrialMatch?', to: '/register', label: 'Create an account' },
  },
  register: {
    title: 'Create your account',
    submit: 'Create account',
    submitting: 'Creating account…',
    schema: z.object({
      email,
      password: z
        .string()
        .min(10, 'Use at least 10 characters.')
        .max(128, 'Use at most 128 characters.'),
    }),
    passwordHint: 'At least 10 characters.',
    autoComplete: 'new-password',
    other: { question: 'Already have an account?', to: '/login', label: 'Log in' },
  },
}

export function AuthPage({ mode }: { mode: keyof typeof pages }) {
  const page = pages[mode]
  const location = useLocation()
  const { data: user } = useUser()
  const signIn = useSignIn(mode)
  const [showPassword, setShowPassword] = useState(false)
  const { register, handleSubmit, formState } = useForm<Credentials>({
    resolver: zodResolver(page.schema),
    defaultValues: { email: '', password: '' },
  })

  // Already logged in, or just succeeded: go to the page they first asked for.
  if (user) return <Navigate to={location.state?.from ?? '/'} replace />

  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <main className="flex flex-col px-6 py-8 sm:px-12">
        <Logo />
        <div className="mx-auto my-auto w-full max-w-sm py-12">
          <h1 className="text-3xl font-bold tracking-tight">{page.title}</h1>
          <form
            noValidate
            className="mt-8 space-y-5"
            onSubmit={handleSubmit((credentials) => signIn.mutate(credentials))}
          >
            <TextField
              label="Email"
              type="email"
              autoComplete="email"
              error={formState.errors.email?.message}
              {...register('email')}
            />
            <TextField
              label="Password"
              type={showPassword ? 'text' : 'password'}
              autoComplete={page.autoComplete}
              hint={page.passwordHint}
              error={formState.errors.password?.message}
              action={
                <button
                  type="button"
                  className="text-sm font-medium text-brand underline-offset-4 hover:underline"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? 'Hide password' : 'Show password'}
                </button>
              }
              {...register('password')}
            />
            {signIn.error && (
              <p role="alert" className="rounded-lg bg-red-50 px-3 py-2.5 text-danger">
                {signIn.error.message}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={signIn.isPending}>
              {signIn.isPending ? page.submitting : page.submit}
            </Button>
          </form>
          <p className="mt-6 text-muted">
            {page.other.question}{' '}
            <Link
              to={page.other.to}
              state={location.state}
              className="font-semibold text-brand underline-offset-4 hover:underline"
            >
              {page.other.label}
            </Link>
          </p>
        </div>
        <p className="text-sm text-muted">A research tool, not medical advice.</p>
      </main>

      <aside className="hidden bg-ink text-white lg:flex lg:items-center lg:px-14">
        <div className="mx-auto w-full max-w-lg">
          <h2 className="mb-8 text-3xl leading-tight font-bold tracking-tight text-balance">
            Every trial rule, checked against the patient’s own notes.
          </h2>
          <ExampleMatch />
        </div>
      </aside>
    </div>
  )
}
