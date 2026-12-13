// A 5-team Swiss stage as the API returns it, 3 wins to advance and 3 losses
// to eliminate. Round 1: Alpha v Charlie, Bravo v Delta, Echo has the bye.
const team = (id, name, seed) => ({ id, name, seed })
export const A = team(1, 'Alpha', 1)
export const B = team(2, 'Bravo', 2)
export const C = team(3, 'Charlie', 3)
export const D = team(4, 'Delta', 4)
export const E = team(5, 'Echo', 5)

const match = (id, round, position, team1, team2, extra = {}) => ({
  id,
  round,
  position,
  team1,
  team2,
  winner_id: null,
  is_bye: false,
  next_match_id: null,
  next_slot: null,
  team1_score: null,
  team2_score: null,
  ...extra,
})

const standing = (t, wins = 0, losses = 0, extra = {}) => ({
  team: t,
  wins,
  losses,
  byes: 0,
  status: 'active',
  ...extra,
})

export const ROUND_ONE = {
  started: true,
  wins_to_advance: 3,
  losses_to_eliminate: 3,
  rounds: [
    {
      round: 1,
      complete: false,
      matches: [
        match(11, 1, 0, A, C),
        match(12, 1, 1, B, D),
        match(13, 1, 2, E, null, { is_bye: true, winner_id: E.id }),
      ],
    },
  ],
  standings: [
    standing(E, 1, 0, { byes: 1 }),
    standing(A),
    standing(B),
    standing(C),
    standing(D),
  ],
  complete: false,
  next_round: 2,
  next_round_blocked_reason:
    'Round 1 still has 2 matches without a result. Report every result before generating round 2.',
}

// ROUND_ONE with every result in: Alpha and Bravo won 2-0.
export const ROUND_ONE_PLAYED = {
  ...ROUND_ONE,
  rounds: [
    {
      round: 1,
      complete: true,
      matches: [
        match(11, 1, 0, A, C, { winner_id: A.id, team1_score: 2, team2_score: 0 }),
        match(12, 1, 1, B, D, { winner_id: B.id, team1_score: 2, team2_score: 0 }),
        match(13, 1, 2, E, null, { is_bye: true, winner_id: E.id }),
      ],
    },
  ],
  standings: [
    standing(A, 1, 0),
    standing(B, 1, 0),
    standing(E, 1, 0, { byes: 1 }),
    standing(C, 0, 1),
    standing(D, 0, 1),
  ],
  next_round_blocked_reason: null,
}

// Round 2 generated after ROUND_ONE_PLAYED: Alpha v Bravo, Echo v Charlie,
// Delta has the bye.
export const ROUND_TWO = {
  ...ROUND_ONE_PLAYED,
  rounds: [
    ...ROUND_ONE_PLAYED.rounds,
    {
      round: 2,
      complete: false,
      matches: [
        match(21, 2, 0, A, B),
        match(22, 2, 1, E, C),
        match(23, 2, 2, D, null, { is_bye: true, winner_id: D.id }),
      ],
    },
  ],
  next_round: 3,
  next_round_blocked_reason:
    'Round 2 still has 2 matches without a result. Report every result before generating round 3.',
}

// A finished stage (1 win to advance, 1 loss to eliminate, 2 teams).
export const COMPLETE = {
  started: true,
  wins_to_advance: 1,
  losses_to_eliminate: 1,
  rounds: [
    {
      round: 1,
      complete: true,
      matches: [match(11, 1, 0, A, B, { winner_id: A.id, team1_score: 2, team2_score: 1 })],
    },
  ],
  standings: [
    standing(A, 1, 0, { status: 'advanced' }),
    standing(B, 0, 1, { status: 'eliminated' }),
  ],
  complete: true,
  next_round: null,
  next_round_blocked_reason: null,
}
