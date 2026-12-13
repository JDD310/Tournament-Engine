// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-10 (PR #7), TE-76 (PR #15). Every commit to it is co-
// authored by Claude. See "AI Assistance" in README.md.

import { BrowserRouter, Route, Routes } from 'react-router-dom'
import SiteLayout from './components/SiteLayout.jsx'
import CreateTournamentPage from './pages/CreateTournamentPage.jsx'
import DashboardPage from './pages/DashboardPage.jsx'
import HomePage from './pages/HomePage.jsx'
import ManageTournamentPage from './pages/ManageTournamentPage.jsx'
import NotFoundPage from './pages/NotFoundPage.jsx'
import TournamentPage from './pages/TournamentPage.jsx'

// Every page shares SiteLayout's header and footer. /t/:id/manage is a fixed
// segment, so it wins over /t/:id/:tab.
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/create" element={<CreateTournamentPage />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/t/:id" element={<TournamentPage />} />
        <Route path="/t/:id/manage" element={<ManageTournamentPage />} />
        <Route path="/t/:id/:tab" element={<TournamentPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
