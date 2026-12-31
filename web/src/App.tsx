import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { t } from './i18n'
import { SessionProvider, useSession } from './lib/session'
import { ChatProvider } from './components/Composer'
import { Shell } from './components/Shell'
import { ErrorNotice } from './components/ui'
import { Today } from './screens/Today'
import { History } from './screens/History'
import { Medicines } from './screens/Medicines'
import { Report } from './screens/Report'
import { Doctor } from './screens/Doctor'
import { CareGraph } from './screens/CareGraph'
import { Profile } from './screens/Profile'
import { AddPatient } from './screens/AddPatient'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 20_000, refetchOnWindowFocus: true } },
})

function Routed() {
  const { isLoading, error, patients, refetch } = useSession()
  if (error) {
    return (
      <div className="center-screen">
        <div style={{ maxWidth: 520, width: '100%' }}>
          <ErrorNotice error={error} onRetry={refetch} />
        </div>
      </div>
    )
  }
  if (isLoading) {
    return (
      <div className="center-screen" role="status" aria-label={t('state.loading')}>
        <div className="skeleton" style={{ width: 220, height: 20 }} />
      </div>
    )
  }
  if (!patients.length) {
    return (
      <div className="main">
        <AddPatient />
      </div>
    )
  }
  return (
    <ChatProvider>
      <Shell>
        <Routes>
          <Route path="/" element={<Today />} />
          <Route path="/history" element={<History />} />
          <Route path="/medicines" element={<Medicines />} />
          <Route path="/report" element={<Report />} />
          <Route path="/doctor" element={<Doctor />} />
          <Route path="/graph" element={<CareGraph />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/new" element={<AddPatient />} />
          <Route path="*" element={<Today />} />
        </Routes>
      </Shell>
    </ChatProvider>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <SessionProvider>
          <Routed />
        </SessionProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
