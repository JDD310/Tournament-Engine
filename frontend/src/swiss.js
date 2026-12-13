// Whether the organizer can report (or correct) this Swiss match: it isn't a
// bye, both teams are known, and it is in the latest round (once the next
// round is generated, earlier results are final because its pairings were
// based on them). The server checks the same rules; this only decides where
// to show the button.
export function canReportSwiss(match, round, swiss) {
  if (match.is_bye || !match.team1 || !match.team2) return false
  return round.round === swiss.rounds.length
}
