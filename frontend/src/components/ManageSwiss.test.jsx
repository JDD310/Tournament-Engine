// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-7 (PR #10), TE-8 (PR #11). Every commit to it is co-authored by
// Claude. See "AI Assistance" in README.md.

import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, mockEveryFetch, SWISS_NOT_STARTED } from '../test/helpers.jsx'
import { COMPLETE, ROUND_ONE, ROUND_ONE_PLAYED, ROUND_TWO } from '../test/swiss.js'
import { SWISS_TIE_MESSAGE } from '../validation.js'
import ManageSwiss from './ManageSwiss.jsx'

afterEach(() => vi.unstubAllGlobals())

function renderPanel(onStarted = vi.fn()) {
  render(<ManageSwiss tournamentId="abc123" adminToken="secret-token" onStarted={onStarted} />)
  return onStarted
}

describe('ManageSwiss', () => {
  it('starts the stage with the organizer token after confirming', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const fetchMock = mockEveryFetch(
      jsonResponse(200, SWISS_NOT_STARTED),
      jsonResponse(201, ROUND_ONE),
    )
    const onStarted = renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Start Swiss stage' }))

    expect(await screen.findByRole('heading', { name: 'Round 1' })).toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[1]
    expect(url).toBe('/api/tournaments/abc123/swiss/rounds')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ round: 1 })
    expect(init.headers['X-Admin-Token']).toBe('secret-token')
    expect(onStarted).toHaveBeenCalledTimes(1)
  })

  it('does nothing if the organizer cancels starting', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    const fetchMock = mockEveryFetch(jsonResponse(200, SWISS_NOT_STARTED))
    const onStarted = renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Start Swiss stage' }))

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(onStarted).not.toHaveBeenCalled()
  })

  it('shows why starting was refused', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    mockEveryFetch(
      jsonResponse(200, SWISS_NOT_STARTED),
      jsonResponse(409, {
        detail: 'A tournament needs at least 2 teams before the Swiss stage can start.',
      }),
      jsonResponse(200, SWISS_NOT_STARTED),
    )
    const onStarted = renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Start Swiss stage' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('at least 2 teams')
    expect(screen.getByRole('button', { name: 'Start Swiss stage' })).toBeEnabled()
    expect(onStarted).not.toHaveBeenCalled()
  })

  it('keeps the next round disabled, with the reason, until every result is in', async () => {
    mockEveryFetch(jsonResponse(200, ROUND_ONE))
    renderPanel()

    const button = await screen.findByRole('button', { name: 'Generate round 2' })
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription(/Round 1 still has 2 matches without a result/)
  })

  it('offers score entry for the latest round only, never for a bye', async () => {
    mockEveryFetch(jsonResponse(200, ROUND_TWO))
    renderPanel()

    await screen.findByRole('heading', { name: 'Round 2' })
    const buttons = screen.getAllByRole('button', { name: /^(Report|Edit) score/ })
    expect(buttons.map((b) => b.getAttribute('aria-label'))).toEqual([
      'Report score: Alpha vs Bravo',
      'Report score: Echo vs Charlie',
    ])
  })

  it('reports a score and shows the updated stage', async () => {
    const fetchMock = mockEveryFetch(
      jsonResponse(200, ROUND_ONE),
      jsonResponse(200, ROUND_ONE_PLAYED),
    )
    renderPanel()

    await userEvent.click(
      await screen.findByRole('button', { name: 'Report score: Alpha vs Charlie' }),
    )
    await userEvent.type(screen.getByLabelText('Alpha'), '2')
    await userEvent.type(screen.getByLabelText('Charlie'), '0')
    await userEvent.click(screen.getByRole('button', { name: 'Save score' }))

    expect(await screen.findByRole('button', { name: 'Generate round 2' })).toBeEnabled()
    // The standings come from the report's response, with no reload.
    const standings = screen.getByRole('table', { name: 'Standings' })
    const charlie = within(standings).getByRole('rowheader', { name: /Charlie/ }).closest('tbody')
    expect(charlie).toHaveTextContent('0-1')
    expect(charlie).toHaveTextContent('L Alpha')
    expect(fetchMock).toHaveBeenCalledTimes(2)
    const [url, init] = fetchMock.mock.calls[1]
    expect(url).toBe('/api/tournaments/abc123/swiss/matches/11/score')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(init.body)).toEqual({ team1_score: 2, team2_score: 0 })
    expect(init.headers['X-Admin-Token']).toBe('secret-token')
  })

  it('refuses a tie with the Swiss message before calling the API', async () => {
    const fetchMock = mockEveryFetch(jsonResponse(200, ROUND_ONE))
    renderPanel()

    await userEvent.click(
      await screen.findByRole('button', { name: 'Report score: Alpha vs Charlie' }),
    )
    await userEvent.type(screen.getByLabelText('Alpha'), '1')
    await userEvent.type(screen.getByLabelText('Charlie'), '1')
    await userEvent.click(screen.getByRole('button', { name: 'Save score' }))

    expect(screen.getByRole('alert')).toHaveTextContent(SWISS_TIE_MESSAGE)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('generates the next round once the current one is done', async () => {
    vi.spyOn(window, 'confirm')
    const fetchMock = mockEveryFetch(
      jsonResponse(200, ROUND_ONE_PLAYED),
      jsonResponse(201, ROUND_TWO),
    )
    const onStarted = renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Generate round 2' }))

    expect(await screen.findByRole('heading', { name: 'Round 2' })).toBeInTheDocument()
    expect(fetchMock.mock.calls[1][0]).toBe('/api/tournaments/abc123/swiss/rounds')
    // The round the button offered, so a stale page can't skip one.
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ round: 2 })
    // Only starting the stage asks for confirmation, and only it locks teams.
    expect(window.confirm).not.toHaveBeenCalled()
    expect(onStarted).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Generate round 3' })).toBeDisabled()
  })

  it('reloads after a refused report, e.g. when another tab moved on', async () => {
    mockEveryFetch(
      jsonResponse(200, ROUND_ONE_PLAYED),
      jsonResponse(409, {
        detail: "This result can't be changed: the next round has already been generated.",
      }),
      jsonResponse(200, ROUND_TWO),
    )
    renderPanel()

    await userEvent.click(
      await screen.findByRole('button', { name: 'Edit score: Alpha vs Charlie' }),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Save score' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('next round has already')
    expect(await screen.findByRole('heading', { name: 'Round 2' })).toBeInTheDocument()
    const roundOne = screen.getByRole('region', { name: 'Round 1' })
    expect(within(roundOne).queryByRole('button', { name: /score/ })).not.toBeInTheDocument()
  })

  it('reloads when another tab already moved the stage on', async () => {
    mockEveryFetch(
      jsonResponse(200, ROUND_ONE_PLAYED),
      jsonResponse(409, {
        detail:
          "Round 2 can't be generated: the next round is round 3. Reload the page to see the " +
          'latest results.',
      }),
      jsonResponse(200, ROUND_TWO),
    )
    renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Generate round 2' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('the next round is round 3')
    expect(await screen.findByRole('heading', { name: 'Round 2' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Generate round 3' })).toBeDisabled()
  })

  it('has no generate button once the stage is complete', async () => {
    mockEveryFetch(jsonResponse(200, COMPLETE))
    renderPanel()

    expect(await screen.findByTestId('swiss-complete')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Generate|Start/ })).not.toBeInTheDocument()
  })
})
