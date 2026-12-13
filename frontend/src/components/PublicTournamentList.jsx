// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FORMAT_LABELS, listPublicTournaments, STATUS_LABELS } from '../api.js'

// The home page's list of public tournaments, newest first. Search, filters
// and paging come with the full directory (TE-78).
export default function PublicTournamentList() {
  const [tournaments, setTournaments] = useState(null)
  const [failed, setFailed] = useState(false)
  // Bumped by "Try again" to reload.
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let cancelled = false
    listPublicTournaments()
      .then((data) => !cancelled && setTournaments(data.tournaments))
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [attempt])

  if (failed) {
    return (
      <>
        <p role="alert" className="form-error">
          Couldn&apos;t load the public tournaments. Please try again in a moment.
        </p>
        <button
          type="button"
          className="secondary"
          onClick={() => {
            setFailed(false)
            setAttempt((n) => n + 1)
          }}
        >
          Try again
        </button>
      </>
    )
  }
  if (tournaments === null) return <p className="muted">Loading public tournaments...</p>
  if (tournaments.length === 0) {
    return (
      <p className="muted">
        No public tournaments yet. Private tournaments aren&apos;t listed here: open the link its
        organizer shared with you.
      </p>
    )
  }

  return (
    <ul className="card-grid tournament-list">
      {tournaments.map((tournament) => {
        const knownStatus = Object.hasOwn(STATUS_LABELS, tournament.status)
        return (
          <li key={tournament.id} className="card">
            <h3>
              <Link to={tournament.public_path}>{tournament.name}</Link>
            </h3>
            <p className="muted">
              {tournament.game} &middot; {FORMAT_LABELS[tournament.format] ?? tournament.format}
            </p>
            <p>
              <span
                className={`status-badge status-${knownStatus ? tournament.status : 'unknown'}`}
              >
                {knownStatus ? STATUS_LABELS[tournament.status] : 'Unknown'}
              </span>
            </p>
          </li>
        )
      })}
    </ul>
  )
}
