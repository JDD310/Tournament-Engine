// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-10 (PR #7). Every commit to it is co-authored by Claude.
// See "AI Assistance" in README.md.

import { BrowserRouter, Route, Routes } from 'react-router-dom'
import CreateTournamentPage from './pages/CreateTournamentPage.jsx'
import ManageTournamentPage from './pages/ManageTournamentPage.jsx'
import NotFoundPage from './pages/NotFoundPage.jsx'
import TournamentPage from './pages/TournamentPage.jsx'

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<CreateTournamentPage />} />
      <Route path="/t/:id" element={<TournamentPage />} />
      <Route path="/t/:id/manage" element={<ManageTournamentPage />} />
      <Route path="*" element={<NotFoundPage />} />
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
