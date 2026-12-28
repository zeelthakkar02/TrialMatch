/** Who is logged in, and how to change that. The server decides; we only cache its answer. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../../lib/api'

export type User = { id: string; email: string; created_at: string }
export type Credentials = { email: string; password: string }

const USER_KEY = ['me']

async function fetchUser(): Promise<User | null> {
  try {
    return await api<User>('/auth/me')
  } catch (error) {
    // 401 isn't a failure here. It is the answer "nobody is logged in".
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

export function useUser() {
  return useQuery({ queryKey: USER_KEY, queryFn: fetchUser, staleTime: 60_000 })
}

export function useSignIn(action: 'login' | 'register') {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (credentials: Credentials) =>
      api<User>(`/auth/${action}`, { method: 'POST', body: credentials }),
    onSuccess: (user) => queryClient.setQueryData(USER_KEY, user),
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/auth/logout', { method: 'POST' }),
    onSuccess: () => {
      queryClient.setQueryData(USER_KEY, null)
      // Forget this person's data, in case someone else logs in on the same computer.
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== USER_KEY[0] })
    },
  })
}
