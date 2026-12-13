// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-7 (PR #10). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { describe, expect, it } from 'vitest'
import { canReportSwiss } from './swiss.js'
import { ROUND_TWO } from './test/swiss.js'
import { SWISS_TIE_MESSAGE, validateScores, validateTournament } from './validation.js'

describe('canReportSwiss', () => {
  const [roundOne, roundTwo] = ROUND_TWO.rounds

  it('allows matches of the latest round', () => {
    expect(canReportSwiss(roundTwo.matches[0], roundTwo, ROUND_TWO)).toBe(true)
  })

  it('refuses earlier rounds, whose results the next pairings used', () => {
    expect(canReportSwiss(roundOne.matches[0], roundOne, ROUND_TWO)).toBe(false)
  })

  it('refuses byes', () => {
    expect(canReportSwiss(roundTwo.matches[2], roundTwo, ROUND_TWO)).toBe(false)
  })
})

describe('Swiss validation', () => {
  const base = { name: 'Cup', game: 'Chess', format: 'swiss' }

  it('accepts thresholds from 1 to 10', () => {
    expect(validateTournament({ ...base, wins_to_advance: '1', losses_to_eliminate: 10 })).toEqual(
      {},
    )
  })

  it.each([
    ['', 'Wins to advance is required.'],
    ['0', 'Wins to advance must be between 1 and 10.'],
    ['-2', 'Wins to advance must be between 1 and 10.'],
    ['2.5', 'Wins to advance must be a whole number.'],
    ['three', 'Wins to advance must be a whole number.'],
  ])('rejects wins_to_advance %j', (value, message) => {
    expect(
      validateTournament({ ...base, wins_to_advance: value, losses_to_eliminate: '3' }),
    ).toEqual({ wins_to_advance: message })
  })

  it('ignores the thresholds for single elimination', () => {
    expect(
      validateTournament({ ...base, format: 'single_elimination', wins_to_advance: '' }),
    ).toEqual({})
  })

  it('uses the given tie message', () => {
    expect(validateScores('1', '1', 'A', 'B', SWISS_TIE_MESSAGE).errors.form).toBe(
      SWISS_TIE_MESSAGE,
    )
  })
})
