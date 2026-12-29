import { Navigate, Route, Routes } from 'react-router'
import { AppLayout } from './components/AppLayout'
import { AuthPage } from './features/auth/AuthPage'
import { RequireUser } from './features/auth/RequireUser'
import { RunPage } from './pages/RunPage'
import { RunsPage } from './pages/RunsPage'
import { SearchPage } from './pages/SearchPage'
import { TrialPage } from './pages/TrialPage'

export function App() {
  return (
    <Routes>
      {/* The keys give each page a fresh form, so errors don't carry over. */}
      <Route path="/login" element={<AuthPage key="login" mode="login" />} />
      <Route path="/register" element={<AuthPage key="register" mode="register" />} />
      <Route element={<RequireUser />}>
        <Route element={<AppLayout />}>
          <Route path="/" element={<SearchPage />} />
          <Route path="/trials/:trialId" element={<TrialPage />} />
          <Route path="/runs" element={<RunsPage />} />
          <Route path="/runs/:runId" element={<RunPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
