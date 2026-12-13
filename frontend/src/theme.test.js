// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-76 (PR #15). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const css = readFileSync('src/index.css', 'utf8')

// The custom properties declared in :root, e.g. { bg: '#0d1117' }.
function rootVariables() {
  const root = css.match(/:root\s*{([^}]*)}/)[1]
  return Object.fromEntries(
    [...root.matchAll(/--([\w-]+):\s*([^;]+);/g)].map(([, name, value]) => [name, value.trim()]),
  )
}

const vars = rootVariables()

// WCAG 2 relative luminance and contrast ratio.
function luminance(hex) {
  const [r, g, b] = hex
    .slice(1)
    .match(/../g)
    .map((h) => parseInt(h, 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

describe('dark theme', () => {
  it('uses the colours from the layout canvas', () => {
    expect(vars).toMatchObject({
      bg: '#0d1117',
      surface: '#151b23',
      'surface-2': '#10151c',
      border: '#232b36',
      'border-strong': '#333d4a',
      text: '#e6edf3',
      muted: '#aeb8c5',
      subtle: '#8b96a5',
      accent: '#b8f34a',
      live: '#ff7a4d',
      'eliminated-bg': '#3b2522',
      'eliminated-text': '#ffb4a3',
    })
  })

  it('uses the layout fonts, with system fallbacks', () => {
    expect(vars['font-heading']).toMatch(/^'Space Grotesk',/)
    expect(vars['font-body']).toMatch(/^Inter,/)
    expect(vars['font-mono']).toMatch(/^'JetBrains Mono',/)
  })

  // Every text colour paired with each background it appears on. 4.5:1 is
  // WCAG AA for body text; some of these are large text, which only needs 3:1.
  const pairs = [
    ['text', ['bg', 'surface', 'surface-2', 'border']],
    ['muted', ['bg', 'surface', 'surface-2', 'border']],
    ['subtle', ['bg', 'surface', 'surface-2', 'border']],
    ['accent', ['bg', 'surface', 'surface-2']],
    ['error', ['bg', 'surface', 'surface-2']],
    ['on-accent', ['accent', 'accent-hover', 'live']],
    ['eliminated-text', ['eliminated-bg']],
  ]
  for (const [fg, backgrounds] of pairs) {
    for (const bg of backgrounds) {
      it(`--${fg} on --${bg} meets WCAG AA (4.5:1)`, () => {
        expect(contrast(vars[fg], vars[bg])).toBeGreaterThanOrEqual(4.5)
      })
    }
  }

  it('computes contrast the WCAG way', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5)
    expect(contrast('#777777', '#ffffff')).toBeCloseTo(4.48, 2)
  })
})
