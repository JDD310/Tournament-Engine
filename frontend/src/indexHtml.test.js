// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-4 (PR #1). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

describe('index.html', () => {
  it('keeps the organizer token out of cross-origin Referer headers', () => {
    const doc = new DOMParser().parseFromString(readFileSync('index.html', 'utf8'), 'text/html')

    expect(doc.querySelector('meta[name="referrer"]')?.getAttribute('content')).toBe('same-origin')
  })
})
