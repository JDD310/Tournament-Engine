// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1), TE-76 (PR #15). Every commit to it is co-authored by
// Claude. See "AI Assistance" in README.md.

import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const doc = () => new DOMParser().parseFromString(readFileSync('index.html', 'utf8'), 'text/html')

describe('index.html', () => {
  it('keeps the organizer token out of cross-origin Referer headers', () => {
    expect(doc().querySelector('meta[name="referrer"]')?.getAttribute('content')).toBe(
      'same-origin',
    )
  })

  it('loads the three layout fonts from Google Fonts', () => {
    const href = doc()
      .querySelector('link[rel="stylesheet"][href^="https://fonts.googleapis.com/"]')
      ?.getAttribute('href')

    for (const family of ['Inter', 'JetBrains+Mono', 'Space+Grotesk']) {
      expect(href).toContain(`family=${family}:`)
    }
    expect(href).toContain('display=swap')
  })
})
