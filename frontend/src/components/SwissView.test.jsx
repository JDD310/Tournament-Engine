// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-7 (PR #10), TE-8 (PR #11). Every commit to it is co-authored by
// Claude. See "AI Assistance" in README.md.

import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { COMPLETE, ROUND_ONE, ROUND_TWO } from '../test/swiss.js'
import SwissView from './SwissView.jsx'

// Each team's standing as [team, record, Buchholz, status, opponents]. A
// team is a tbody: its row, then a "Played:" row listing its opponents, one
// list entry per match, joined with ' | ' here so they can be told apart.
function rows() {
  const table = screen.getByRole('table', { name: 'Standings' })
  return [...table.querySelectorAll('tbody')].map((team) => {
    const [main, played] = team.querySelectorAll('tr')
    const cells = [...main.querySelectorAll('th, td')].map((c) => c.textContent.trim())
    const entries = [...played.querySelectorAll('li')].map((li) => li.textContent.trim())
    return [...cells, entries.length ? entries.join(' | ') : played.textContent.trim()]
  })
}

describe('SwissView', () => {
  it('renders nothing before the stage starts', () => {
    const { container } = render(
      <SwissView swiss={{ ...ROUND_ONE, started: false, rounds: [] }} />,
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('shows the thresholds, each record, Buchholz, status and opponents', () => {
    render(<SwissView swiss={COMPLETE} />)

    expect(screen.getByText(/1 win to advance, 1 loss to eliminate/)).toBeInTheDocument()
    const table = screen.getByRole('table', { name: 'Standings' })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Team', 'Record', 'BH', 'Status'])
    expect(within(table).getByRole('columnheader', { name: 'Buchholz' })).toHaveTextContent('BH')
    expect(rows()).toEqual([
      ['1 Alpha', '1-0', '0', 'Advanced', 'W Bravo'],
      ['2 Bravo', '0-1', '1', 'Eliminated', 'L Alpha'],
    ])
    expect(screen.getByTestId('swiss-complete')).toHaveTextContent('Swiss stage complete')
  })

  it('counts byes in the record and says so', () => {
    render(<SwissView swiss={ROUND_ONE} />)

    expect(rows()[0]).toEqual(['5 Echo', '1-0 (1 bye)', '0', 'Playing', 'Bye'])
    expect(screen.getByText('(1 bye)', { exact: false })).toHaveClass('standings-byes')
    expect(screen.queryByTestId('swiss-complete')).not.toBeInTheDocument()
  })

  it('lists opponents in round order, including byes and the match still to play', () => {
    render(<SwissView swiss={ROUND_TWO} />)

    const table = screen.getByRole('table', { name: 'Standings' })
    const bravo = table.querySelector('tbody')
    // The ' · ' between entries is CSS, so jsdom's text runs them together.
    expect(within(bravo).getAllByRole('row')[1]).toHaveTextContent(
      'Played: W DeltaAlpha (to play)',
    )

    expect(rows()).toEqual([
      ['2 Bravo', '1-0', '1', 'Playing', 'W Delta | Alpha (to play)'],
      ['1 Alpha', '1-0', '0', 'Playing', 'W Charlie | Bravo (to play)'],
      ['5 Echo', '1-0 (1 bye)', '0', 'Playing', 'Bye | Charlie (to play)'],
      ['4 Delta', '1-1 (1 bye)', '1', 'Playing', 'L Bravo | Bye'],
      ['3 Charlie', '0-1', '1', 'Playing', 'L Alpha | Echo (to play)'],
    ])
    expect(screen.getAllByTitle('Won against')[0]).toHaveTextContent('W')
    expect(screen.getAllByTitle('Lost to')[0]).toHaveTextContent('L')
  })

  it('keeps the order the API ranked the teams in, tiebreakers included', () => {
    // Bravo and Alpha are both 1-0: Bravo is first on Buchholz despite the
    // lower seed. The page must not re-sort by seed.
    render(<SwissView swiss={ROUND_TWO} />)

    expect(rows().map((row) => row[0])).toEqual([
      '2 Bravo',
      '1 Alpha',
      '5 Echo',
      '4 Delta',
      '3 Charlie',
    ])
    expect(screen.getByText(/BH is the Buchholz score/)).toHaveTextContent(
      'BH is the Buchholz score: the total wins of the opponents a team has played. Teams on the same record are ranked by it, then by seed.',
    )
  })

  it('says when a team has no opponents yet', () => {
    const swiss = {
      ...COMPLETE,
      standings: [{ ...COMPLETE.standings[0], opponents: [] }],
    }
    render(<SwissView swiss={swiss} />)

    expect(rows()[0][4]).toBe('Played: nobody yet')
  })

  it('puts the standings in their own sideways-scrolling box', () => {
    render(<SwissView swiss={COMPLETE} />)

    expect(screen.getByRole('table', { name: 'Standings' }).parentElement).toHaveClass(
      'standings-scroll',
    )
  })

  it('lists the rounds latest first, with byes and winners', () => {
    render(<SwissView swiss={ROUND_TWO} />)

    const headings = screen.getAllByRole('heading', { name: /^Round \d$/ })
    expect(headings.map((h) => h.textContent)).toEqual(['Round 2', 'Round 1'])

    const firstMatch = screen.getByRole('list', { name: 'Round 1, match 1' })
    expect(firstMatch).toHaveTextContent('Alpha2 (won)')
    expect(firstMatch).toHaveTextContent('Charlie0')
    const bye = screen.getByRole('list', { name: 'Round 2, match 3' })
    expect(bye).toHaveTextContent('Delta')
    expect(bye).toHaveTextContent('Bye')
  })

  it('shows match actions only where the caller provides them', () => {
    render(
      <SwissView
        swiss={ROUND_TWO}
        renderMatchActions={(match, round) =>
          round.round === 2 && <button type="button">{`Act ${match.id}`}</button>
        }
      />,
    )

    expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual([
      'Act 21',
      'Act 22',
      'Act 23',
    ])
  })
})
