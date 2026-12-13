// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-70 (PR #3), TE-6 (PR #5), TE-7 (PR #10), TE-12 (PR #18).
// Every commit to it is co-authored by Claude. See "AI Assistance" in
// README.md.

import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SIX_TEAM_BRACKET } from '../test/brackets.js'
import { jsonResponse, mockFetch, NO_BRACKET, renderAt, TOURNAMENT } from '../test/helpers.jsx'

afterEach(() => vi.unstubAllGlobals())

describe('ManageTournamentPage', () => {
  it('shows the tournament with its organizer and public links', async () => {
    mockFetch(jsonResponse(200, TOURNAMENT))
    renderAt('/t/abc123/manage#token=secret-token')

    expect(await screen.findByRole('heading', { name: 'Friday Night Smash' })).toBeInTheDocument()
    expect(screen.getByText(/Single elimination/)).toBeInTheDocument()
    expect(screen.getByTestId('admin-url')).toHaveTextContent(
      '/t/abc123/manage#token=secret-token',
    )
    expect(screen.getByTestId('public-url')).toHaveTextContent('/t/abc123')
  })

  it('sends the token only in the X-Admin-Token header', async () => {
    const fetchMock = mockFetch(jsonResponse(200, TOURNAMENT))
    renderAt('/t/abc123/manage#token=secret-token')

    await screen.findByRole('heading', { name: 'Friday Night Smash' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/tournaments/abc123/admin')
    expect(url).not.toContain('secret-token')
    expect(init.headers['X-Admin-Token']).toBe('secret-token')
  })

  it('does not accept the old query-string link', async () => {
    const fetchMock = mockFetch()
    renderAt('/t/abc123/manage?token=secret-token')

    expect(await screen.findByRole('alert')).toHaveTextContent('missing its access token')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('refuses to load without a token', async () => {
    const fetchMock = mockFetch()
    renderAt('/t/abc123/manage')

    expect(await screen.findByRole('alert')).toHaveTextContent('missing its access token')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows the server error for an invalid token', async () => {
    mockFetch(
      jsonResponse(403, {
        detail: 'A valid organizer link is required to manage this tournament.',
      }),
    )
    renderAt('/t/abc123/manage#token=wrong')

    expect(await screen.findByRole('alert')).toHaveTextContent('valid organizer link is required')
  })

  it('saves edits with the organizer token', async () => {
    const fetchMock = mockFetch(
      jsonResponse(200, TOURNAMENT),
      jsonResponse(200, { ...TOURNAMENT, name: 'Renamed Cup' }),
    )
    renderAt('/t/abc123/manage#token=secret-token')

    const nameInput = await screen.findByLabelText('Tournament name')
    await userEvent.clear(nameInput)
    await userEvent.type(nameInput, 'Renamed Cup')
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByRole('heading', { name: 'Renamed Cup' })).toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[1]
    expect(url).toBe('/api/tournaments/abc123')
    expect(url).not.toContain('secret-token')
    expect(init.method).toBe('PATCH')
    expect(init.headers['X-Admin-Token']).toBe('secret-token')
  })

  it('shows a share card with a QR code of the public link', async () => {
    mockFetch(jsonResponse(200, TOURNAMENT))
    renderAt('/t/abc123/manage#token=secret-token')

    const publicUrl = `${window.location.origin}/t/abc123`
    expect(
      await screen.findByRole('img', { name: `QR code that opens ${publicUrl}` }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('public-url')).toHaveAttribute('href', publicUrl)
    expect(screen.getByRole('button', { name: 'Copy link' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Download QR code' })).toBeInTheDocument()
    // The organizer token never goes into the shared link or its QR code.
    expect(screen.getByTestId('qr-code').outerHTML).not.toContain('secret-token')
    expect(screen.getByTestId('public-url')).not.toHaveTextContent('secret-token')
  })

  it('makes the tournament public', async () => {
    const fetchMock = mockFetch(
      jsonResponse(200, TOURNAMENT),
      jsonResponse(200, { ...TOURNAMENT, visibility: 'public' }),
    )
    renderAt('/t/abc123/manage#token=secret-token')

    expect(await screen.findByRole('radio', { name: /Private/ })).toBeChecked()
    expect(screen.getByText(/isn't listed on the home page/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: /Public/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Changes saved.')).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: /Public/ })).toBeChecked()
    expect(screen.getByText(/Anyone can find this tournament/)).toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[1]
    expect(url).toBe('/api/tournaments/abc123')
    expect(init.method).toBe('PATCH')
    expect(JSON.parse(init.body)).toEqual({
      name: 'Friday Night Smash',
      game: 'Super Smash Bros.',
      visibility: 'public',
    })
  })

  it('shows a public tournament as public', async () => {
    mockFetch(jsonResponse(200, { ...TOURNAMENT, visibility: 'public' }))
    renderAt('/t/abc123/manage#token=secret-token')

    expect(await screen.findByRole('radio', { name: /Public/ })).toBeChecked()
    expect(screen.getByRole('radio', { name: /Private/ })).not.toBeChecked()
  })

  it('validates edits before saving', async () => {
    const fetchMock = mockFetch(jsonResponse(200, TOURNAMENT))
    renderAt('/t/abc123/manage#token=secret-token')

    await userEvent.clear(await screen.findByLabelText('Game'))
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(screen.getByText('Game is required.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe('ManageTournamentPage bracket', () => {
  it('reloads the team list as locked after generating the bracket', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const teams = [
      { id: 1, name: 'Alpha', seed: 1 },
      { id: 2, name: 'Bravo', seed: 2 },
    ]
    let generated = false
    const fetchMock = vi.fn(async (url, init) => {
      const method = init?.method ?? 'GET'
      if (url === '/api/tournaments/abc123/admin') return jsonResponse(200, TOURNAMENT)
      if (url === '/api/tournaments/abc123/teams') {
        return jsonResponse(200, { locked: generated, teams })
      }
      if (url === '/api/tournaments/abc123/bracket' && method === 'POST') {
        generated = true
        return jsonResponse(201, SIX_TEAM_BRACKET)
      }
      if (url === '/api/tournaments/abc123/bracket') return jsonResponse(200, NO_BRACKET)
      throw new Error(`unexpected ${method} ${url}`)
    })
    vi.stubGlobal('fetch', fetchMock)
    renderAt('/t/abc123/manage#token=secret-token')

    await userEvent.click(await screen.findByRole('button', { name: 'Generate Bracket' }))

    expect(
      await screen.findByText('The bracket has been generated, so the team list is locked.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add team' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Final' })).toBeInTheDocument()
  })

  it('shows the Swiss panel instead of the bracket for a Swiss tournament', async () => {
    const fetchMock = mockFetch(
      jsonResponse(200, {
        ...TOURNAMENT,
        format: 'swiss',
        wins_to_advance: 2,
        losses_to_eliminate: 3,
      }),
    )
    renderAt('/t/abc123/manage#token=secret-token')

    expect(
      await screen.findByText(/Swiss · 2 wins to advance, 3 losses to eliminate/),
    ).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Start Swiss stage' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Bracket' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Generate Bracket' })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
