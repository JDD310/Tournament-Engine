// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-7 (PR #10). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { useEffect, useState } from 'react'
import { generateSwissRound, getSwiss, reportSwissScore } from '../api.js'
import { canReportSwiss } from '../swiss.js'
import { SWISS_TIE_MESSAGE } from '../validation.js'
import ScoreEntry from './ScoreEntry.jsx'
import SwissView from './SwissView.jsx'

// The organizer's Swiss panel: a Start button until round 1 exists, then the
// standings and rounds with score entry on the latest round, and a "Generate
// round N" button that is enabled once every result of the current round is
// in. onStarted runs after round 1 is generated (the team list is locked from
// then on).
export default function ManageSwiss({ tournamentId, adminToken, onStarted }) {
  const [swiss, setSwiss] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    getSwiss(tournamentId)
      .then((data) => !cancelled && setSwiss(data))
      .catch((err) => !cancelled && setLoadError(err.message))
    return () => {
      cancelled = true
    }
  }, [tournamentId])

  async function handleGenerate() {
    const starting = !swiss.started
    if (starting) {
      const question =
        'Start the Swiss stage and pair round 1 from the current seeding? The team list ' +
        'will be locked.'
      if (!window.confirm(question)) return
    }
    setBusy(true)
    setMessage(null)
    try {
      setSwiss(await generateSwissRound(tournamentId, adminToken, swiss.next_round))
      if (starting) onStarted?.()
    } catch (err) {
      setMessage(err.message)
      // Another tab may have generated the round already; show what the
      // server has.
      if (err.status === 409) {
        try {
          const latest = await getSwiss(tournamentId)
          setSwiss(latest)
          if (starting && latest.started) onStarted?.()
        } catch {
          // Keep the original message.
        }
      }
    } finally {
      setBusy(false)
    }
  }

  // Resolves to whether the score was saved. After a refusal the stage is
  // reloaded, in case another tab changed it (e.g. generated the next round).
  async function handleReport(match, team1Score, team2Score) {
    setMessage(null)
    try {
      setSwiss(await reportSwissScore(tournamentId, adminToken, match.id, team1Score, team2Score))
      return true
    } catch (err) {
      setMessage(err.message)
      if (err.status === 404 || err.status === 409) {
        try {
          setSwiss(await getSwiss(tournamentId))
        } catch {
          // Keep the original message.
        }
      }
      return false
    }
  }

  let body
  if (loadError) {
    body = (
      <p role="alert" className="form-error">
        {loadError}
      </p>
    )
  } else if (!swiss) {
    body = <p>Loading Swiss stage...</p>
  } else {
    // Before round 1 the team list can still change in the panel above, so
    // the server decides whether there are enough teams. After that, only
    // results reported here change whether the next round can be generated.
    const blocked = swiss.started ? swiss.next_round_blocked_reason : null
    body = (
      <>
        {!swiss.started && (
          <p className="muted">
            Round 1 pairs the top half of the seeds against the bottom half (with 8 teams: 1 v 5,
            2 v 6, 3 v 7, 4 v 8). Later rounds pair teams with the same record, and nobody plays
            the same team twice unless no other pairing is left. With an odd number of teams, one
            gets a bye, which counts as a win.
          </p>
        )}
        {!swiss.complete && (
          <div className="swiss-next-round">
            <button
              type="button"
              onClick={handleGenerate}
              disabled={busy || Boolean(blocked)}
              aria-describedby={blocked ? 'swiss-next-round-reason' : undefined}
            >
              {busy
                ? 'Generating...'
                : swiss.started
                  ? `Generate round ${swiss.next_round}`
                  : 'Start Swiss stage'}
            </button>
            {blocked && (
              <p id="swiss-next-round-reason" className="muted">
                {blocked}
              </p>
            )}
          </div>
        )}
        <SwissView
          swiss={swiss}
          renderMatchActions={(match, round) =>
            canReportSwiss(match, round, swiss) && (
              <ScoreEntry
                key={match.id}
                match={match}
                tieMessage={SWISS_TIE_MESSAGE}
                onSubmit={(team1, team2) => handleReport(match, team1, team2)}
              />
            )
          }
        />
      </>
    )
  }

  return (
    <section aria-labelledby="swiss-heading">
      <h2 id="swiss-heading">Swiss stage</h2>
      {message && (
        <p role="alert" className="form-error">
          {message}
        </p>
      )}
      {body}
    </section>
  )
}
