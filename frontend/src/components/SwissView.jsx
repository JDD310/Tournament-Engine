// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-7 (PR #10), TE-8 (PR #11). Every commit to it is co-authored by
// Claude. See "AI Assistance" in README.md.

import { SWISS_STATUS_LABELS } from '../api.js'
import { MatchCard } from './BracketView.jsx'

// Each match a team has played, round 1 first: "W Alpha" or "L Alpha", "Bye"
// for a bye, and the current round's opponent marked as still to play. The
// list comes from the API in round order.
function Opponents({ opponents }) {
  if (opponents.length === 0) return <span className="muted">nobody yet</span>
  return (
    <ol>
      {opponents.map((opponent, index) => {
        if (!opponent.team) return <li key={index}>Bye</li>
        if (!opponent.result) {
          return (
            <li key={index}>
              {opponent.team.name} <span className="muted">(to play)</span>
            </li>
          )
        }
        const won = opponent.result === 'win'
        return (
          <li key={index}>
            <abbr title={won ? 'Won against' : 'Lost to'}>{won ? 'W' : 'L'}</abbr>{' '}
            {opponent.team.name}
          </li>
        )
      })}
    </ol>
  )
}

// A Swiss stage: the standings (each team's W-L record, Buchholz tiebreaker,
// whether it has advanced, been eliminated or is still playing, and who it
// has played), then the rounds, latest first so the round being played is at
// the top. Used by the public page and the management page.
//
// swiss: the Swiss view as returned by GET /api/tournaments/{id}/swiss.
// renderMatchActions(match, round): optional; its result is shown under each
// match. Only the management page passes it, so the public view stays
// read-only.
export default function SwissView({ swiss, renderMatchActions }) {
  if (!swiss?.started) return null
  return (
    <>
      {swiss.complete && (
        <p className="champion" data-testid="swiss-complete">
          Swiss stage complete: every team has advanced or been eliminated.
        </p>
      )}
      <p className="muted">
        {swiss.wins_to_advance} {swiss.wins_to_advance === 1 ? 'win' : 'wins'} to advance,{' '}
        {swiss.losses_to_eliminate} {swiss.losses_to_eliminate === 1 ? 'loss' : 'losses'} to
        eliminate.
      </p>
      <h3 id="swiss-standings">Standings</h3>
      <div className="standings-scroll">
        <table className="standings" aria-labelledby="swiss-standings">
          <thead>
            <tr>
              <th scope="col">Team</th>
              <th scope="col">Record</th>
              <th scope="col" aria-label="Buchholz">
                <abbr title="Buchholz">BH</abbr>
              </th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          {/* One tbody per team: its row, then who it has played on a full
              width line below, which keeps the table narrow enough for a
              phone. */}
          {swiss.standings.map((standing) => (
            <tbody key={standing.team.id} className="standings-team">
              <tr>
                <th scope="row">
                  {standing.team.seed !== null && (
                    <span className="bracket-seed">{standing.team.seed}</span>
                  )}{' '}
                  {standing.team.name}
                </th>
                <td>
                  {standing.wins}-{standing.losses}
                  {standing.byes > 0 && (
                    <span className="muted standings-byes">
                      {' '}
                      ({standing.byes} {standing.byes === 1 ? 'bye' : 'byes'})
                    </span>
                  )}
                </td>
                <td>{standing.buchholz}</td>
                <td>
                  <span className={`swiss-status swiss-status-${standing.status}`}>
                    {SWISS_STATUS_LABELS[standing.status] ?? standing.status}
                  </span>
                </td>
              </tr>
              <tr>
                <td colSpan={4} className="standings-opponents">
                  <span className="muted">Played:</span>{' '}
                  <Opponents opponents={standing.opponents} />
                </td>
              </tr>
            </tbody>
          ))}
        </table>
      </div>
      <p className="muted standings-note">
        BH is the Buchholz score: the total wins of the opponents a team has played. Teams on
        the same record are ranked by it, then by seed.
      </p>
      {[...swiss.rounds].reverse().map((round) => {
        const headingId = `swiss-round-${round.round}`
        const name = `Round ${round.round}`
        return (
          <section key={round.round} className="swiss-round" aria-labelledby={headingId}>
            <h3 id={headingId}>{name}</h3>
            <ol className="bracket-matches swiss-matches">
              {round.matches.map((match, index) => (
                <MatchCard
                  key={match.id}
                  match={match}
                  label={`${name}, match ${index + 1}`}
                  actions={renderMatchActions?.(match, round)}
                  winnerText="(won)"
                />
              ))}
            </ol>
          </section>
        )
      })}
    </>
  )
}
