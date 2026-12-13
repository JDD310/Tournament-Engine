// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-76 (PR #15). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { Link } from 'react-router-dom'

// Placeholder for the organizer dashboard (TE-80). There are no accounts, so
// for now it explains how organizers get back to a tournament.
export default function DashboardPage() {
  return (
    <main>
      <h1>Organizer dashboard</h1>
      <p>A list of the tournaments you run isn&apos;t available yet.</p>
      <p className="muted">
        To manage a tournament, open the organizer link you saved when you created it. It ends in{' '}
        <span className="code">#token=</span> followed by your private token. Anyone with that link
        can manage the tournament, so keep it to yourself.
      </p>
      <p>
        <Link to="/create" className="button-link">
          Create a new tournament
        </Link>
      </p>
    </main>
  )
}
