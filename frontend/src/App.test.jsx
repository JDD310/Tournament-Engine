// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-76 (PR #15). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, mockFetch, renderAt, TOURNAMENT } from './test/helpers.jsx'

afterEach(() => vi.unstubAllGlobals())

const PUBLIC_VIEW = {
  tournament: TOURNAMENT,
  teams: { locked: false, teams: [] },
  bracket: { generated: false, rounds: [], champion: null },
  swiss: null,
}

function header() {
  return screen.getByRole('banner')
}

describe('site layout', () => {
  it.each([
    ['/', () => screen.getByRole('heading', { level: 1, name: /Run the bracket/ })],
    ['/create', () => screen.getByRole('heading', { name: 'Create a tournament' })],
    ['/dashboard', () => screen.getByRole('heading', { name: 'Organizer dashboard' })],
    ['/no/such/page', () => screen.getByRole('heading', { name: 'Page not found' })],
  ])('shows the shared header and footer on %s', (path, pageHeading) => {
    vi.stubGlobal('fetch', vi.fn())
    renderAt(path)

    expect(pageHeading()).toBeInTheDocument()
    expect(header()).toBeInTheDocument()
    expect(screen.getByRole('contentinfo')).toHaveTextContent('Tournament Engine')
  })

  it.each([
    ['/t/abc123', PUBLIC_VIEW, 'Friday Night Smash'],
    ['/t/abc123/manage#token=secret-token', TOURNAMENT, 'Manage tournament'],
  ])('shows the shared header and footer on %s', async (path, response, text) => {
    mockFetch(jsonResponse(200, response))
    renderAt(path)
    expect(await screen.findByText(text)).toBeInTheDocument()
    expect(header()).toBeInTheDocument()
    expect(screen.getByRole('contentinfo')).toBeInTheDocument()
  })

  it('has every header link, pointing where the story says', () => {
    vi.stubGlobal('fetch', vi.fn())
    renderAt('/dashboard')
    const nav = within(screen.getByRole('navigation', { name: 'Main' }))

    const expected = {
      'Tournament Engine': '/',
      Browse: '/#browse',
      Formats: '/#formats',
      'Organizer dashboard': '/dashboard',
      'Join with code': '/#join',
      'Create tournament': '/create',
    }
    for (const [name, href] of Object.entries(expected)) {
      expect(nav.getByRole('link', { name })).toHaveAttribute('href', href)
    }
    expect(nav.getByRole('link', { name: 'Organizer dashboard' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(nav.getByRole('link', { name: 'Create tournament' })).not.toHaveAttribute('aria-current')
  })

  it('reaches every header link with the keyboard, in reading order', async () => {
    vi.stubGlobal('fetch', vi.fn())
    renderAt('/dashboard')
    const order = [
      'Skip to main content',
      'Tournament Engine',
      'Browse',
      'Formats',
      'Organizer dashboard',
      'Join with code',
      'Create tournament',
    ]
    for (const name of order) {
      await userEvent.tab()
      expect(document.activeElement).toHaveAccessibleName(name)
    }
  })

  it('goes to the create form from the header with the keyboard', async () => {
    vi.stubGlobal('fetch', vi.fn())
    renderAt('/')
    within(header()).getByRole('link', { name: 'Create tournament' }).focus()
    await userEvent.keyboard('{Enter}')

    expect(screen.getByRole('heading', { name: 'Create a tournament' })).toBeInTheDocument()
    expect(screen.getByLabelText('Tournament name')).toBeInTheDocument()
  })

  it('opens the home page sections the header links to', async () => {
    vi.stubGlobal('fetch', vi.fn())
    renderAt('/dashboard')
    await userEvent.click(within(header()).getByRole('link', { name: 'Formats' }))

    const formats = document.getElementById('formats')
    expect(formats).toHaveTextContent('Single elimination')
    expect(formats).toHaveTextContent('Swiss')
    expect(formats).toHaveFocus()
    expect(document.getElementById('browse')).toBeInTheDocument()
    expect(document.getElementById('join')).toBeInTheDocument()
  })

  it('skips to the content without changing the URL', async () => {
    mockFetch(jsonResponse(200, TOURNAMENT))
    renderAt('/t/abc123/manage#token=secret-token')
    expect(await screen.findByText('Manage tournament')).toBeInTheDocument()

    // fireEvent.click returns false when the click's default (following the
    // href, which would replace #token=...) was prevented.
    expect(fireEvent.click(screen.getByRole('link', { name: 'Skip to main content' }))).toBe(false)

    expect(document.getElementById('main-content')).toHaveFocus()
    // Still signed in: the token in the fragment wasn't replaced.
    expect(screen.getByTestId('admin-url')).toHaveTextContent('#token=secret-token')
  })
})

describe('routes', () => {
  it('serves the create form at /create, not /', () => {
    vi.stubGlobal('fetch', vi.fn())
    renderAt('/')
    expect(screen.queryByLabelText('Tournament name')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Start a tournament' })).toHaveAttribute(
      'href',
      '/create',
    )
  })

  it.each(['bracket', 'swiss', 'matches', 'info'])(
    'shows the tournament page for the %s tab',
    async (tab) => {
      const fetchMock = mockFetch(jsonResponse(200, PUBLIC_VIEW))
      renderAt(`/t/abc123/${tab}`)

      expect(await screen.findByRole('heading', { name: 'Friday Night Smash' })).toBeInTheDocument()
      expect(fetchMock).toHaveBeenCalledWith('/api/tournaments/abc123/public', expect.anything())
    },
  )

  it('shows the not-found page for an unknown tab, without calling the API', () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    renderAt('/t/abc123/standingz')

    expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('still opens the organizer page at /t/:id/manage', async () => {
    mockFetch(jsonResponse(200, TOURNAMENT))
    renderAt('/t/abc123/manage#token=secret-token')
    expect(await screen.findByText('Manage tournament')).toBeInTheDocument()
  })

  it('explains the dashboard until it exists', () => {
    vi.stubGlobal('fetch', vi.fn())
    renderAt('/dashboard')
    expect(screen.getByRole('main')).toHaveTextContent('#token=')
    expect(screen.getByRole('link', { name: 'Create a new tournament' })).toHaveAttribute(
      'href',
      '/create',
    )
  })
})
