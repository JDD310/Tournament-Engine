// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QUIET_ZONE, qrModules, qrPath } from '../qr.js'
import ShareCard from './ShareCard.jsx'

const URL = 'https://tournaments.example.com/t/abc123'

function renderCard(props = {}) {
  return render(
    <ShareCard
      publicUrl={URL}
      tournamentName="Friday Night Smash"
      visibility="private"
      {...props}
    />,
  )
}

function stubClipboard(writeText) {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

afterEach(() => {
  vi.restoreAllMocks()
  delete navigator.clipboard
})

describe('ShareCard', () => {
  it('shows the public link and a QR code of it', () => {
    renderCard()

    expect(screen.getByTestId('public-url')).toHaveAttribute('href', URL)
    expect(screen.getByTestId('public-url')).toHaveTextContent(URL)
    const qr = screen.getByRole('img', { name: `QR code that opens ${URL}` })
    const units = qrModules(URL).length + 2 * QUIET_ZONE
    expect(qr).toHaveAttribute('viewBox', `0 0 ${units} ${units}`)
    expect(qr.querySelector('path')).toHaveAttribute('d', qrPath(qrModules(URL)))
    // Black on a white background, so it scans off the dark page.
    expect(qr.querySelector('rect')).toHaveAttribute('fill', '#ffffff')
    expect(qr.querySelector('path')).toHaveAttribute('fill', '#000000')
  })

  it.each([
    ['private', /isn't listed on the home page/],
    ['public', /Anyone can find this tournament on the home page/],
  ])('explains who can find a %s tournament', (visibility, text) => {
    renderCard({ visibility })

    expect(screen.getByText(text)).toBeInTheDocument()
  })

  it('copies the public link', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderCard()

    fireEvent.click(screen.getByRole('button', { name: 'Copy link' }))

    expect(await screen.findByText('Link copied.')).toHaveAttribute('role', 'status')
    expect(writeText).toHaveBeenCalledWith(URL)
  })

  it('says so when the link could not be copied', async () => {
    stubClipboard(vi.fn().mockRejectedValue(new Error('denied')))
    renderCard()

    fireEvent.click(screen.getByRole('button', { name: 'Copy link' }))

    expect(await screen.findByText(/Couldn't copy the link/)).toBeInTheDocument()
  })

  it('says so when the browser has no clipboard', async () => {
    renderCard()

    fireEvent.click(screen.getByRole('button', { name: 'Copy link' }))

    expect(await screen.findByText(/Couldn't copy the link/)).toBeInTheDocument()
  })

  it('downloads the QR code as a large PNG named after the tournament', () => {
    const context = { fillRect: vi.fn(), fillStyle: '' }
    const getContext = vi
      .spyOn(HTMLCanvasElement.prototype, 'getContext')
      .mockReturnValue(context)
    let canvasSize = null
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockImplementation(function (type) {
      canvasSize = [this.width, this.height]
      return `data:${type};base64,AAAA`
    })
    const clicked = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      clicked.push({ href: this.href, download: this.download, attached: this.isConnected })
    })
    renderCard()

    fireEvent.click(screen.getByRole('button', { name: 'Download QR code' }))

    expect(getContext).toHaveBeenCalledWith('2d')
    expect(clicked).toEqual([
      { href: 'data:image/png;base64,AAAA', download: 'friday-night-smash-qr.png', attached: true },
    ])
    // The temporary link is removed again.
    expect(document.querySelector('a[download]')).toBeNull()
    const modules = qrModules(URL)
    const units = modules.length + 2 * QUIET_ZONE
    const scale = canvasSize[0] / units
    expect(Number.isInteger(scale)).toBe(true)
    expect(canvasSize[0]).toBeGreaterThanOrEqual(1200)
    expect(canvasSize[1]).toBe(canvasSize[0])
    // A white background, then one square per dark module.
    const dark = modules.flat().filter(Boolean).length
    expect(context.fillRect).toHaveBeenCalledTimes(1 + dark)
    expect(context.fillRect).toHaveBeenNthCalledWith(1, 0, 0, canvasSize[0], canvasSize[1])
    // The top-left finder pattern starts after the quiet zone.
    expect(context.fillRect).toHaveBeenNthCalledWith(
      2,
      QUIET_ZONE * scale,
      QUIET_ZONE * scale,
      scale,
      scale,
    )
  })

  it('says so when the image could not be created', () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click')
    renderCard()

    fireEvent.click(screen.getByRole('button', { name: 'Download QR code' }))

    expect(screen.getByRole('alert')).toHaveTextContent("couldn't create the image")
    expect(click).not.toHaveBeenCalled()
  })
})
