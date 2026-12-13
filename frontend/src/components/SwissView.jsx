import { SWISS_STATUS_LABELS } from '../api.js'
import { MatchCard } from './BracketView.jsx'

// A Swiss stage: the standings (each team's W-L record and whether it has
// advanced, been eliminated or is still playing), then the rounds, latest
// first so the round being played is at the top. Used by the public page and
// the management page.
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
      <table className="standings" aria-labelledby="swiss-standings">
        <thead>
          <tr>
            <th scope="col">Team</th>
            <th scope="col">Record</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {swiss.standings.map((standing) => (
            <tr key={standing.team.id}>
              <th scope="row">
                {standing.team.seed !== null && (
                  <span className="bracket-seed">{standing.team.seed}</span>
                )}{' '}
                {standing.team.name}
              </th>
              <td>
                {standing.wins}-{standing.losses}
                {standing.byes > 0 && (
                  <span className="muted">
                    {' '}
                    ({standing.byes} {standing.byes === 1 ? 'bye' : 'byes'})
                  </span>
                )}
              </td>
              <td>
                <span className={`swiss-status swiss-status-${standing.status}`}>
                  {SWISS_STATUS_LABELS[standing.status] ?? standing.status}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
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
