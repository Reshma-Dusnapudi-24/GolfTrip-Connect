import { lazy, useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'

import ProtectedRoute from './features/auth/components/ProtectedRoute'
import LoginPage from './features/auth/pages/LoginPage'
import RegisterPage from './features/auth/pages/RegisterPage'
import { restoreSession } from './features/auth/services/session'
import { useAuthStore } from './features/auth/store/auth.store'
import AppShell from './layout/AppShell'
import { Loading } from './ui'
import OperationsPage from './features/operations/OperationsPage'
import SettingsPage from './features/settings/SettingsPage'

const DashboardPage = lazy(() => import('./features/dashboard/pages/DashboardPage'))
const StatusPage = lazy(() => import('./features/account/StatusPage'))
const PreferencesPage = lazy(() => import('./features/account/PreferencesPage'))
const VerifyEmailPage = lazy(() => import('./features/account/VerifyEmailPage'))
const JoinPage = lazy(() => import('./features/account/JoinPage'))
const MyGroupsPage = lazy(() => import('./features/groups/pages/MyGroupsPage'))
const CreateGroupPage = lazy(() => import('./features/groups/pages/CreateGroupPage'))
const GroupDetailsPage = lazy(() => import('./features/groups/pages/GroupDetailsPage'))
const MyTripsPage = lazy(() => import('./features/trips/pages/MyTripsPage'))
const CreateTripPage = lazy(() => import('./features/trips/pages/CreateTripPage'))
const EditTripPage = lazy(() => import('./features/trips/pages/EditTripPage'))
const TripLayout = lazy(() => import('./features/trip/TripLayout'))
const HomeTab = lazy(() => import('./features/trip/HomeTab'))
const PeopleTab = lazy(() => import('./features/trip/PeopleTab'))
const DecideTab = lazy(() => import('./features/trip/DecideTab'))
const DecisionPage = lazy(() => import('./features/trip/DecisionPage'))
const PlanTab = lazy(() => import('./features/trip/PlanTab'))
const MoneyTab = lazy(() => import('./features/trip/MoneyTab'))
const PlayTab = lazy(() => import('./features/trip/PlayTab'))
const RoundPage = lazy(() => import('./features/trip/RoundPage'))
const MemoriesTab = lazy(() => import('./features/trip/MemoriesTab'))

/** After signing in, go back to the link that was opened, such as an invitation. */
function SignedOutOnly({ children }: { children: React.ReactNode }) {
  const status = useAuthStore((s) => s.status)
  const from = (useLocation().state as { from?: string } | null)?.from
  return status === 'out' ? <>{children}</> : <Navigate to={from ?? '/dashboard'} replace />
}

export default function App() {
  const status = useAuthStore((s) => s.status)
  useEffect(() => { void restoreSession() }, [])
  if (status === 'starting') return <Loading label="Opening GolfTrip Connect" />
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<SignedOutOnly><LoginPage /></SignedOutOnly>} />
        <Route path="/register" element={<SignedOutOnly><RegisterPage /></SignedOutOnly>} />
        <Route element={<AppShell />}>
          <Route path="/verify-email" element={<VerifyEmailPage />} />
        </Route>
        <Route element={<ProtectedRoute />}>
          <Route element={<AppShell />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/status" element={<StatusPage />} />
            <Route path="/preferences" element={<PreferencesPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/operations" element={<OperationsPage />} />
            <Route path="/join" element={<JoinPage />} />
            <Route path="/groups" element={<MyGroupsPage />} />
            <Route path="/groups/create" element={<CreateGroupPage />} />
            <Route path="/groups/:groupId" element={<GroupDetailsPage />} />
            <Route path="/trips" element={<MyTripsPage />} />
            <Route path="/trips/create" element={<CreateTripPage />} />
            <Route path="/trips/:tripId/edit" element={<EditTripPage />} />
            {/* Outside the trip workspace so it opens without a connection. */}
            <Route path="/trips/:tripId/play/:roundId" element={<RoundPage />} />
            <Route path="/trips/:tripId" element={<TripLayout />}>
              <Route index element={<HomeTab />} />
              <Route path="people" element={<PeopleTab />} />
              <Route path="decide" element={<DecideTab />} />
              <Route path="decide/:decisionId" element={<DecisionPage />} />
              <Route path="plan" element={<PlanTab />} />
              <Route path="money" element={<MoneyTab />} />
              <Route path="play" element={<PlayTab />} />
              <Route path="memories" element={<MemoriesTab />} />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
