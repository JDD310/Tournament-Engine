// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-70 (PR #3), TE-7 (PR #10), TE-76 (PR #15), TE-12 (PR
// #18). Every commit to it is co-authored by Claude. See "AI Assistance" in
// README.md.

import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, mockFetch, renderAt, TOURNAMENT } from '../test/helpers.jsx'

afterEach(() => vi.unstubAllGlobals())

describe('CreateTournamentPage', () => {
  it('shows required-field errors without calling the API', async () => {
    const fetchMock = mockFetch()
    renderAt('/create')

    await userEvent.click(screen.getByRole('button', { name: 'Create tournament' }))

    expect(screen.getByText('Tournament name is required.')).toBeInTheDocument()
    expect(screen.getByText('Game is required.')).toBeInTheDocument()
    expect(screen.getByLabelText('Tournament name')).toHaveAttribute('aria-invalid', 'true')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('creates the tournament and lands on the management page', async () => {
    const fetchMock = mockFetch(
      jsonResponse(201, {
        ...TOURNAMENT,
        admin_token: 'secret-token',
        admin_path: '/t/abc123/manage#token=secret-token',
      }),
      jsonResponse(200, TOURNAMENT),
    )
    renderAt('/create')

    await userEvent.type(screen.getByLabelText('Tournament name'), 'Friday Night Smash')
    await userEvent.type(screen.getByLabelText('Game'), 'Super Smash Bros.')
    expect(screen.getByLabelText('Format')).toHaveValue('single_elimination')
    await userEvent.click(screen.getByRole('button', { name: 'Create tournament' }))

    expect(await screen.findByText('Manage tournament')).toBeInTheDocument()
    expect(screen.getByText(/Tournament created/)).toHaveAttribute('role', 'status')

    const [createUrl, createInit] = fetchMock.mock.calls[0]
    expect(createUrl).toBe('/api/tournaments')
    expect(createInit.method).toBe('POST')
    expect(JSON.parse(createInit.body)).toEqual({
      name: 'Friday Night Smash',
      game: 'Super Smash Bros.',
      format: 'single_elimination',
      visibility: 'private',
    })
    const [adminUrl, adminInit] = fetchMock.mock.calls[1]
    expect(adminUrl).toBe('/api/tournaments/abc123/admin')
    expect(fetchMock.mock.calls.every(([url]) => !url.includes('secret-token'))).toBe(true)
    expect(adminInit.headers['X-Admin-Token']).toBe('secret-token')
  })

  it('shows field errors returned by the server', async () => {
    mockFetch(
      jsonResponse(422, {
        detail: 'Please fix the highlighted fields.',
        errors: [{ field: 'game', message: 'Game must be 100 characters or fewer.' }],
      }),
    )
    renderAt('/create')

    await userEvent.type(screen.getByLabelText('Tournament name'), 'Cup')
    await userEvent.type(screen.getByLabelText('Game'), 'Chess')
    await userEvent.click(screen.getByRole('button', { name: 'Create tournament' }))

    expect(await screen.findByText('Game must be 100 characters or fewer.')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Please fix the highlighted fields.')
  })

  it('creates a Swiss tournament with its win and loss thresholds', async () => {
    const fetchMock = mockFetch(
      jsonResponse(201, {
        ...TOURNAMENT,
        format: 'swiss',
        admin_token: 'secret-token',
        admin_path: '/t/abc123/manage#token=secret-token',
      }),
      jsonResponse(200, { ...TOURNAMENT, format: 'swiss' }),
    )
    renderAt('/create')

    expect(screen.queryByLabelText('Wins to advance')).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Tournament name'), 'Swiss Cup')
    await userEvent.type(screen.getByLabelText('Game'), 'Counter-Strike 2')
    await userEvent.selectOptions(screen.getByLabelText('Format'), 'swiss')
    expect(screen.getByLabelText('Wins to advance')).toHaveValue(3)
    expect(screen.getByLabelText('Losses to eliminate')).toHaveValue(3)
    await userEvent.clear(screen.getByLabelText('Losses to eliminate'))
    await userEvent.type(screen.getByLabelText('Losses to eliminate'), '2')
    await userEvent.click(screen.getByRole('button', { name: 'Create tournament' }))

    expect(await screen.findByText('Manage tournament')).toBeInTheDocument()
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      name: 'Swiss Cup',
      game: 'Counter-Strike 2',
      format: 'swiss',
      visibility: 'private',
      wins_to_advance: 3,
      losses_to_eliminate: 2,
    })
  })

  it('is private unless the organizer picks Public', async () => {
    const fetchMock = mockFetch(
      jsonResponse(201, {
        ...TOURNAMENT,
        visibility: 'public',
        admin_token: 'secret-token',
        admin_path: '/t/abc123/manage#token=secret-token',
      }),
      jsonResponse(200, { ...TOURNAMENT, visibility: 'public' }),
    )
    renderAt('/create')

    expect(screen.getByRole('radio', { name: /Private/ })).toBeChecked()
    expect(screen.getByRole('radio', { name: /Public/ })).not.toBeChecked()
    await userEvent.type(screen.getByLabelText('Tournament name'), 'Open Cup')
    await userEvent.type(screen.getByLabelText('Game'), 'Chess')
    await userEvent.click(screen.getByRole('radio', { name: /Public/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Create tournament' }))

    expect(await screen.findByText('Manage tournament')).toBeInTheDocument()
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toMatchObject({ visibility: 'public' })
  })

  it('checks the thresholds before calling the API', async () => {
    const fetchMock = mockFetch()
    renderAt('/create')

    await userEvent.type(screen.getByLabelText('Tournament name'), 'Swiss Cup')
    await userEvent.type(screen.getByLabelText('Game'), 'Counter-Strike 2')
    await userEvent.selectOptions(screen.getByLabelText('Format'), 'swiss')
    await userEvent.clear(screen.getByLabelText('Wins to advance'))
    await userEvent.type(screen.getByLabelText('Wins to advance'), '11')
    await userEvent.clear(screen.getByLabelText('Losses to eliminate'))
    await userEvent.click(screen.getByRole('button', { name: 'Create tournament' }))

    expect(screen.getByText('Wins to advance must be between 1 and 10.')).toBeInTheDocument()
    expect(screen.getByText('Losses to eliminate is required.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
