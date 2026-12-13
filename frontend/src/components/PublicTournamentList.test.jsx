// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, mockFetch, renderAt, TOURNAMENT } from '../test/helpers.jsx'

afterEach(() => vi.unstubAllGlobals())

const OPEN_CUP = {
  ...TOURNAMENT,
  id: 'open1',
  name: 'Open Cup',
  game: 'Chess',
  format: 'swiss',
  public_path: '/t/open1',
  visibility: 'public',
  status: 'in_progress',
}
const SPRING_SMASH = {
  ...TOURNAMENT,
  id: 'spring1',
  name: 'Spring Smash',
  public_path: '/t/spring1',
  visibility: 'public',
  status: 'complete',
}

function browseSection() {
  return document.getElementById('browse')
}

describe('public tournaments on the home page', () => {
  it('lists the public tournaments with links to their pages', async () => {
    const fetchMock = mockFetch(jsonResponse(200, { tournaments: [OPEN_CUP, SPRING_SMASH] }))
    renderAt('/')

    const browse = within(browseSection())
    expect(await browse.findByRole('link', { name: 'Open Cup' })).toHaveAttribute(
      'href',
      '/t/open1',
    )
    expect(browse.getByRole('link', { name: 'Spring Smash' })).toHaveAttribute(
      'href',
      '/t/spring1',
    )
    const items = browse.getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Chess · Swiss')
    expect(items[0]).toHaveTextContent('In progress')
    expect(items[1]).toHaveTextContent('Super Smash Bros. · Single elimination')
    expect(items[1]).toHaveTextContent('Complete')
    expect(fetchMock).toHaveBeenCalledWith('/api/tournaments', expect.anything())
  })

  it('opens a tournament from the list', async () => {
    mockFetch(
      jsonResponse(200, { tournaments: [OPEN_CUP] }),
      jsonResponse(200, {
        tournament: OPEN_CUP,
        teams: { locked: false, teams: [] },
        bracket: { generated: false, rounds: [], champion: null },
        swiss: null,
      }),
    )
    renderAt('/')

    await userEvent.click(await within(browseSection()).findByRole('link', { name: 'Open Cup' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Open Cup' })).toBeInTheDocument()
  })

  it('says when there are no public tournaments', async () => {
    mockFetch(jsonResponse(200, { tournaments: [] }))
    renderAt('/')

    expect(
      await within(browseSection()).findByText(/No public tournaments yet/),
    ).toBeInTheDocument()
  })

  it('shows an error with a retry when the list fails to load', async () => {
    mockFetch(
      jsonResponse(500, { detail: 'boom' }),
      jsonResponse(200, { tournaments: [OPEN_CUP] }),
    )
    renderAt('/')

    const browse = within(browseSection())
    expect(await browse.findByRole('alert')).toHaveTextContent(
      "Couldn't load the public tournaments",
    )
    await userEvent.click(browse.getByRole('button', { name: 'Try again' }))

    expect(await browse.findByRole('link', { name: 'Open Cup' })).toBeInTheDocument()
    expect(browse.queryByRole('alert')).not.toBeInTheDocument()
  })
})
