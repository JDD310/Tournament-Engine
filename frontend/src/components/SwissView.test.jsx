import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { COMPLETE, ROUND_ONE, ROUND_TWO } from '../test/swiss.js'
import SwissView from './SwissView.jsx'

function rows() {
  const table = screen.getByRole('table', { name: 'Standings' })
  return within(table)
    .getAllByRole('row')
    .slice(1)
    .map((row) => [...row.querySelectorAll('th, td')].map((c) => c.textContent.trim()))
}

describe('SwissView', () => {
  it('renders nothing before the stage starts', () => {
    const { container } = render(
      <SwissView swiss={{ ...ROUND_ONE, started: false, rounds: [] }} />,
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('shows the thresholds, each record and status', () => {
    render(<SwissView swiss={COMPLETE} />)

    expect(screen.getByText(/1 win to advance, 1 loss to eliminate/)).toBeInTheDocument()
    expect(rows()).toEqual([
      ['1 Alpha', '1-0', 'Advanced'],
      ['2 Bravo', '0-1', 'Eliminated'],
    ])
    expect(screen.getByTestId('swiss-complete')).toHaveTextContent('Swiss stage complete')
  })

  it('counts byes in the record and says so', () => {
    render(<SwissView swiss={ROUND_ONE} />)

    expect(rows()[0]).toEqual(['5 Echo', '1-0 (1 bye)', 'Playing'])
    expect(screen.queryByTestId('swiss-complete')).not.toBeInTheDocument()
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
