// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-5 (PR #4), TE-6 (PR #5), TE-9 (PR #6), TE-10 (PR #7),
// TE-7 (PR #10), TE-12 (PR #18). Every commit to it is co-authored by Claude.
// See "AI Assistance" in README.md.

export const FORMAT_LABELS = {
  single_elimination: 'Single elimination',
  swiss: 'Swiss',
}

// A Swiss team's status, derived by the API from its record and the
// tournament's win/loss thresholds.
export const SWISS_STATUS_LABELS = {
  active: 'Playing',
  advanced: 'Advanced',
  eliminated: 'Eliminated',
}

// Who can find a tournament (TE-12). Anyone with the link can open either.
export const VISIBILITY_OPTIONS = [
  { value: 'private', label: 'Private', hint: 'Only people with the link or QR code can find it.' },
  { value: 'public', label: 'Public', hint: 'Listed on the home page for anyone to find.' },
]

export const VISIBILITY_LABELS = Object.fromEntries(
  VISIBILITY_OPTIONS.map((option) => [option.value, option.label]),
)

// The API derives status from the bracket and the final's result.
export const STATUS_LABELS = {
  setting_up: 'Setting up',
  in_progress: 'In progress',
  complete: 'Complete',
}

export class ApiError extends Error {
  constructor(status, message, fieldErrors = {}) {
    super(message)
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

async function request(path, { method = 'GET', body, adminToken } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (adminToken) headers['X-Admin-Token'] = adminToken

  const response = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await response.json().catch(() => null)

  if (!response.ok) {
    const fieldErrors = {}
    for (const err of data?.errors ?? []) fieldErrors[err.field] = err.message
    const message =
      typeof data?.detail === 'string' ? data.detail : 'Something went wrong. Please try again.'
    throw new ApiError(response.status, message, fieldErrors)
  }
  return data
}

// fields: { name, game, format, visibility }, plus wins_to_advance and
// losses_to_eliminate for a Swiss tournament (the API defaults them to 3).
// visibility defaults to private.
export function createTournament(fields) {
  return request('/api/tournaments', { method: 'POST', body: fields })
}

// Resolves to { tournaments }: the newest public tournaments, newest first.
// Private tournaments are never listed.
export function listPublicTournaments() {
  return request('/api/tournaments')
}

// Public, read-only: resolves to { tournament, teams, bracket } from one read.
export function getPublicView(id) {
  return request(`/api/tournaments/${encodeURIComponent(id)}/public`)
}

export function getTournamentAsAdmin(id, adminToken) {
  return request(`/api/tournaments/${encodeURIComponent(id)}/admin`, { adminToken })
}

export function updateTournament(id, adminToken, fields) {
  return request(`/api/tournaments/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: fields,
    adminToken,
  })
}

function teamsPath(id, suffix = '') {
  return `/api/tournaments/${encodeURIComponent(id)}/teams${suffix}`
}

// Resolves to { locked, teams }, with teams in seed order (unseeded last).
export function listTeams(id) {
  return request(teamsPath(id))
}

export function addTeam(id, adminToken, name) {
  return request(teamsPath(id), { method: 'POST', body: { name }, adminToken })
}

export function renameTeam(id, adminToken, teamId, name) {
  return request(teamsPath(id, `/${teamId}`), { method: 'PATCH', body: { name }, adminToken })
}

export function removeTeam(id, adminToken, teamId) {
  return request(teamsPath(id, `/${teamId}`), { method: 'DELETE', adminToken })
}

// teamIds: the seeded teams, top seed first. Teams left out become unseeded.
export function setSeeding(id, adminToken, teamIds) {
  return request(teamsPath(id, '/seeding'), {
    method: 'PUT',
    body: { team_ids: teamIds },
    adminToken,
  })
}

// Resolves to { generated, rounds }. rounds is empty until it is generated.
export function getBracket(id) {
  return request(`/api/tournaments/${encodeURIComponent(id)}/bracket`)
}

// Generates the single-elimination bracket and locks the team list.
export function generateBracket(id, adminToken) {
  return request(`/api/tournaments/${encodeURIComponent(id)}/bracket`, {
    method: 'POST',
    adminToken,
  })
}

// Reports (or corrects) a match's score. The higher score wins and advances.
// Resolves to the updated bracket.
export function reportScore(id, adminToken, matchId, team1Score, team2Score) {
  return request(`/api/tournaments/${encodeURIComponent(id)}/matches/${matchId}/score`, {
    method: 'PUT',
    body: { team1_score: team1Score, team2_score: team2Score },
    adminToken,
  })
}

function swissPath(id, suffix = '') {
  return `/api/tournaments/${encodeURIComponent(id)}/swiss${suffix}`
}

// Resolves to { started, wins_to_advance, losses_to_eliminate, rounds,
// standings, complete, next_round, next_round_blocked_reason }.
export function getSwiss(id) {
  return request(swissPath(id))
}

// Generates Swiss round `round` (round 1 locks the team list). Pass the view's
// next_round: the API refuses (409) if the stage has moved on since, so a
// page left open can't skip a round. Resolves to the updated Swiss view.
export function generateSwissRound(id, adminToken, round) {
  return request(swissPath(id, '/rounds'), { method: 'POST', body: { round }, adminToken })
}

// Reports (or corrects) a Swiss match. Resolves to the updated Swiss view.
export function reportSwissScore(id, adminToken, matchId, team1Score, team2Score) {
  return request(swissPath(id, `/matches/${matchId}/score`), {
    method: 'PUT',
    body: { team1_score: team1Score, team2_score: team2Score },
    adminToken,
  })
}
