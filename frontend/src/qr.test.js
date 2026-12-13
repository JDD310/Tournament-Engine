// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import jsQR from 'jsqr'
import { describe, expect, it } from 'vitest'
import { QUIET_ZONE, qrModules, qrPath, slugify } from './qr.js'

const URL = 'https://tournament-engine.example.run.app/t/AbC123-_'

// The modules as an RGBA image, black on white with the quiet zone, `scale`
// pixels per module: what qrCanvas draws, without needing a real canvas.
function toImage(modules, scale = 4) {
  const units = modules.length + 2 * QUIET_ZONE
  const width = units * scale
  const data = new Uint8ClampedArray(width * width * 4).fill(255)
  modules.forEach((row, y) =>
    row.forEach((dark, x) => {
      if (!dark) return
      for (let dy = 0; dy < scale; dy++) {
        for (let dx = 0; dx < scale; dx++) {
          const px = (x + QUIET_ZONE) * scale + dx
          const py = (y + QUIET_ZONE) * scale + dy
          data.fill(0, (py * width + px) * 4, (py * width + px) * 4 + 3)
        }
      }
    }),
  )
  return { data, width }
}

// The modules back from qrPath's "M{x} {y}h1v1h-1z" squares.
function pathToModules(path, size) {
  const modules = Array.from({ length: size }, () => Array(size).fill(false))
  for (const [, x, y] of path.matchAll(/M(\d+) (\d+)h1v1h-1z/g)) {
    modules[Number(y) - QUIET_ZONE][Number(x) - QUIET_ZONE] = true
  }
  return modules
}

describe('qrModules', () => {
  it('encodes the URL so a scanner reads it back exactly', () => {
    const { data, width } = toImage(qrModules(URL))

    expect(jsQR(data, width, width)?.data).toBe(URL)
  })

  it('is a square of a valid QR size', () => {
    const modules = qrModules(URL)

    // Version v is 17 + 4v modules square.
    expect((modules.length - 17) % 4).toBe(0)
    expect(modules.every((row) => row.length === modules.length)).toBe(true)
  })

  it('has the three finder patterns in its corners', () => {
    const modules = qrModules(URL)
    const n = modules.length
    for (const [top, left] of [
      [0, 0],
      [0, n - 7],
      [n - 7, 0],
    ]) {
      // A finder pattern's outer ring and centre are dark; the ring inside is light.
      expect(modules[top][left]).toBe(true)
      expect(modules[top + 6][left + 6]).toBe(true)
      expect(modules[top + 1][left + 1]).toBe(false)
      expect(modules[top + 3][left + 3]).toBe(true)
    }
  })
})

describe('qrPath', () => {
  it('draws exactly the dark modules, inside the quiet zone', () => {
    const modules = qrModules(URL)

    expect(pathToModules(qrPath(modules), modules.length)).toEqual(modules)
  })

  it('round-trips through a scanner', () => {
    const modules = qrModules(URL)
    const { data, width } = toImage(pathToModules(qrPath(modules), modules.length))

    expect(jsQR(data, width, width)?.data).toBe(URL)
  })
})

describe('slugify', () => {
  it.each([
    ['Friday Night Smash', 'friday-night-smash'],
    ['  Café Cup #3!  ', 'cafe-cup-3'],
    ['***', 'tournament'],
    ['日本語', 'tournament'],
    ['a'.repeat(80), 'a'.repeat(60)],
  ])('turns %j into %j', (name, slug) => {
    expect(slugify(name)).toBe(slug)
  })
})
