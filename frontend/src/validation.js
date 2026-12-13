// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-5 (PR #4), TE-9 (PR #6), TE-7 (PR #10). Every commit to
// it is co-authored by Claude. See "AI Assistance" in README.md.

export const MAX_LENGTH = 100

function requiredText(value, label) {
  const trimmed = value.trim()
  if (!trimmed) return `${label} is required.`
  if (trimmed.length > MAX_LENGTH) return `${label} must be ${MAX_LENGTH} characters or fewer.`
  return null
}

// Mirror the Swiss threshold limits in backend/app/schemas.py.
export const DEFAULT_SWISS_THRESHOLD = 3
export const MIN_SWISS_THRESHOLD = 1
export const MAX_SWISS_THRESHOLD = 10

function thresholdError(value, label) {
  const trimmed = String(value ?? '').trim()
  if (!trimmed) return `${label} is required.`
  if (!/^-?\d+$/.test(trimmed)) return `${label} must be a whole number.`
  const number = Number(trimmed)
  if (number < MIN_SWISS_THRESHOLD || number > MAX_SWISS_THRESHOLD) {
    return `${label} must be between ${MIN_SWISS_THRESHOLD} and ${MAX_SWISS_THRESHOLD}.`
  }
  return null
}

// Mirrors the backend rules so most mistakes are caught before submitting.
// The Swiss thresholds are only checked when the format is Swiss.
export function validateTournament({
  name,
  game,
  format,
  wins_to_advance: winsToAdvance,
  losses_to_eliminate: lossesToEliminate,
}) {
  const errors = {}
  const nameError = requiredText(name, 'Tournament name')
  if (nameError) errors.name = nameError
  const gameError = requiredText(game, 'Game')
  if (gameError) errors.game = gameError
  if (format !== undefined && !format) errors.format = 'Format is required.'
  if (format === 'swiss') {
    const winsError = thresholdError(winsToAdvance, 'Wins to advance')
    if (winsError) errors.wins_to_advance = winsError
    const lossesError = thresholdError(lossesToEliminate, 'Losses to eliminate')
    if (lossesError) errors.losses_to_eliminate = lossesError
  }
  return errors
}

// Same comparison as the backend: ignores case, surrounding whitespace and
// repeated inner whitespace. The server has the final say (it also folds
// characters like "ß"), so this only catches the common cases early.
export function teamNameKey(name) {
  return name.trim().split(/\s+/).join(' ').toLowerCase()
}

export function validateTeamName(name, teams, ownId = null) {
  const error = requiredText(name, 'Team name')
  if (error) return error
  const key = teamNameKey(name)
  if (teams.some((team) => team.id !== ownId && teamNameKey(team.name) === key)) {
    return `A team named "${name.trim()}" is already in this tournament.`
  }
  return null
}

// Mirror MAX_SCORE in backend/app/schemas.py.
export const MAX_SCORE = 999999

function scoreError(value, label) {
  const trimmed = String(value).trim()
  if (!trimmed) return `${label} is required.`
  if (/^-\d+$/.test(trimmed)) return `${label} can't be negative.`
  if (!/^\d+$/.test(trimmed)) return `${label} must be a whole number.`
  if (Number(trimmed) > MAX_SCORE) {
    return `${label} must be ${MAX_SCORE.toLocaleString('en-US')} or less.`
  }
  return null
}

export const ELIMINATION_TIE_MESSAGE =
  "Elimination matches can't end in a tie. Enter the score that decided the winner."
export const SWISS_TIE_MESSAGE =
  "Swiss matches can't end in a tie: every match needs a winner for the W-L records. " +
  'Enter the score that decided the winner.'

// Scores for a match: whole numbers, 0 or more, and not a tie (tieMessage
// says why, per format). Returns { errors, team1, team2 }: errors has
// team1/team2/form messages; the scores are numbers when there are no errors.
export function validateScores(
  team1Value,
  team2Value,
  team1Label,
  team2Label,
  tieMessage = ELIMINATION_TIE_MESSAGE,
) {
  const errors = {}
  const team1Error = scoreError(team1Value, `${team1Label}'s score`)
  if (team1Error) errors.team1 = team1Error
  const team2Error = scoreError(team2Value, `${team2Label}'s score`)
  if (team2Error) errors.team2 = team2Error
  const team1 = Number(String(team1Value).trim())
  const team2 = Number(String(team2Value).trim())
  if (!team1Error && !team2Error && team1 === team2) {
    errors.form = tieMessage
  }
  return { errors, team1, team2 }
}
