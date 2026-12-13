// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-6 (PR #5), TE-10 (PR #7), TE-7 (PR #10), TE-76 (PR #15),
// TE-11 (PR #17). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ApiError, FORMAT_LABELS, getPublicView, STATUS_LABELS } from '../api.js'
import BracketView from '../components/BracketView.jsx'
import SwissView from '../components/SwissView.jsx'
import { useLiveUpdates } from '../useLiveUpdates.js'
import NotFoundPage from './NotFoundPage.jsx'

const UNKNOWN_STATUS_LABEL = 'Unavailable'

// Tabs that /t/:id/:tab accepts (TE-89 gives each its own content; until
// then every tab shows the whole page). Any other tab is a not-found page.
const TABS = new Set(['bracket', 'swiss', 'matches', 'info'])

// Public, read-only tournament page for spectators: the details, the status,
// and the bracket with scores, or for a Swiss tournament the standings and
// rounds (before either starts, the teams so far).
// It never shows edit controls; organizers manage from /t/:id/manage.
export default function TournamentPage() {
  const { id, tab } = useParams()
  const unknownTab = tab !== undefined && !TABS.has(tab)
  const [view, setView] = useState(null)
  // 'not-found' for a 404; 'failed' for a network or server error.
  const [error, setError] = useState(null)
  const [attempt, setAttempt] = useState(0)
  // Once the page has loaded, new results arrive over Server-Sent Events
  // (TE-11). If that connection fails the page still shows what it loaded.
  const live = useLiveUpdates(id, view !== null && !unknownTab, setView)

  useEffect(() => {
    if (unknownTab) return
    let cancelled = false
    getPublicView(id)
      .then((data) => !cancelled && setView(data))
      .catch((err) => {
        if (cancelled) return
        setError(err instanceof ApiError && err.status === 404 ? 'not-found' : 'failed')
      })
    return () => {
      cancelled = true
    }
  }, [id, attempt, unknownTab])

  if (unknownTab || error === 'not-found') return <NotFoundPage />
  if (error === 'failed') {
    return (
      <main>
        <h1>Couldn't load this tournament</h1>
        <p role="alert" className="form-error">
          Something went wrong on our side or with the connection. Please try again in a moment.
        </p>
        <button
          type="button"
          onClick={() => {
            setError(null)
            setAttempt((n) => n + 1)
          }}
        >
          Try again
        </button>
      </main>
    )
  }
  if (!view) {
    return (
      <main>
        <p>Loading...</p>
      </main>
    )
  }

  const { tournament, teams, bracket, swiss } = view
  // A status this page doesn't know yet (added to the API later) gets a
  // neutral label and badge rather than its raw value.
  const knownStatus = Object.hasOwn(STATUS_LABELS, tournament.status)
  return (
    <main>
      <h1>{tournament.name}</h1>
      <p className="tournament-meta">
        {tournament.game} &middot; {FORMAT_LABELS[tournament.format] ?? tournament.format}
      </p>
      <p className="tournament-status">
        Status:{' '}
        <span
          className={`status-badge status-${knownStatus ? tournament.status : 'unknown'}`}
          data-testid="status"
        >
          {knownStatus ? STATUS_LABELS[tournament.status] : UNKNOWN_STATUS_LABEL}
        </span>
        <LiveIndicator state={live} />
      </p>
      {tournament.format === 'swiss' ? (
        <section aria-labelledby="swiss-heading">
          <h2 id="swiss-heading">Swiss stage</h2>
          {swiss?.started ? (
            <SwissView swiss={swiss} />
          ) : (
            <>
              <p className="muted">The Swiss stage hasn't started yet.</p>
              <TeamsSoFar teams={teams.teams} />
            </>
          )}
        </section>
      ) : (
        <section aria-labelledby="bracket-heading">
          <h2 id="bracket-heading">Bracket</h2>
          {bracket.generated ? (
            <BracketView bracket={bracket} />
          ) : (
            <>
              <p className="muted">The bracket hasn't been generated yet.</p>
              <TeamsSoFar teams={teams.teams} />
            </>
          )}
        </section>
      )}
    </main>
  )
}

// Says whether results update by themselves. Nothing while connecting (the
// first second or two), with the tab hidden, or without EventSource support.
function LiveIndicator({ state }) {
  let text = null
  if (state === 'live') text = 'Live: new results appear automatically'
  if (state === 'reconnecting') text = 'Reconnecting to live updates; refresh to see new results'
  return (
    <span className={`live-indicator live-${state}`} aria-live="polite" data-testid="live">
      {text}
    </span>
  )
}

function TeamsSoFar({ teams }) {
  if (teams.length === 0) return <p className="muted">No teams have joined yet.</p>
  return (
    <>
      <h3>Teams ({teams.length})</h3>
      <ol className="team-list public-team-list" aria-label="Teams">
        {teams.map((team) => (
          <li key={team.id} className="team-row">
            <span>
              {team.seed !== null && <span className="team-seed">{team.seed}</span>} {team.name}
            </span>
          </li>
        ))}
      </ol>
    </>
  )
}
