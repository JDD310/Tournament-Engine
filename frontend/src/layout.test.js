// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-10 (PR #7), TE-7 (PR #10), TE-8 (PR #11), TE-76 (PR #15). Every commit
// to it is co-authored by Claude. See "AI Assistance" in README.md.

import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

// A smoke test only. jsdom doesn't lay pages out, so this checks that the CSS
// rules which keep the bracket readable on a phone are still there. The real
// layout check is a person loading the page at 360px and 400px wide.
const css = readFileSync('src/index.css', 'utf8')

// Parse with jsdom's own CSS parser (the test environment), so formatting,
// comments and nested @media blocks don't matter.
function parse(source) {
  const style = document.createElement('style')
  style.textContent = source
  document.head.append(style)
  const rules = [...style.sheet.cssRules]
  style.remove()
  return rules
}

// The value `property` ends up with for `selector`: the last declaration wins,
// so a later rule overriding an earlier one is taken into account. `media`
// limits the search to rules inside an @media block with that condition.
function declared(selector, property, { media = null, source = css } = {}) {
  let value = ''
  const visit = (rules, inMedia) => {
    for (const rule of rules) {
      if (rule.media) {
        visit(rule.cssRules, rule.media.mediaText)
      } else if (
        inMedia === media &&
        rule.selectorText?.split(',').some((s) => s.trim() === selector)
      ) {
        value = rule.style.getPropertyValue(property) || value
      }
    }
  }
  visit(parse(source), null)
  return value
}

const PHONE = { media: '(max-width: 30rem)' }
const UNDER_768 = { media: '(max-width: 767.98px)' }

describe('mobile layout (smoke test)', () => {
  it('lets only team names wrap in the Swiss standings', () => {
    // Wrapping every cell let the table squeeze Record and Status until
    // "Record" and "Eliminated" broke mid-word at 360px.
    expect(declared('.standings tbody th', 'overflow-wrap')).toBe('anywhere')
    for (const selector of ['.standings th', '.standings td', '.standings thead th']) {
      expect(declared(selector, 'overflow-wrap')).not.toBe('anywhere')
    }
    expect(declared('.standings td', 'white-space')).toBe('nowrap')
    expect(declared('.standings thead th', 'white-space')).toBe('nowrap')
  })

  it('keeps the Swiss standings narrow enough for a phone', () => {
    // Opponents are a full-width line under each team rather than a fifth
    // column, and they wrap; a bye count drops under the record. If the
    // table still can't fit, it scrolls in its own box, not the page.
    expect(declared('.standings td.standings-opponents', 'white-space')).toBe('normal')
    expect(declared('.standings-opponents li', 'overflow-wrap')).toBe('anywhere')
    expect(declared('.standings-byes', 'display')).toBe('block')
    expect(declared('.standings-scroll', 'overflow-x')).toBe('auto')
    expect(declared('.standings-scroll', 'max-width')).toBe('100%')
  })

  it('scrolls the bracket sideways inside its own box', () => {
    expect(declared('.bracket', 'overflow-x')).toBe('auto')
    expect(declared('.bracket', 'max-width')).toBe('100%')
  })

  it('has narrow-screen rules for the page and the bracket', () => {
    expect(declared('main', 'padding', PHONE)).not.toBe('')
    expect(declared('.bracket-round', 'min-width', PHONE)).not.toBe('')
    expect(declared('.bracket-hint', 'display', PHONE)).toBe('block')
  })

  it("doesn't depend on how the CSS is formatted", () => {
    const squashed = css.replace(/\s+/g, ' ').replace(/\s*([{};:])\s*/g, '$1')
    expect(declared('.bracket', 'overflow-x', { source: squashed })).toBe('auto')
    expect(declared('.bracket-hint', 'display', { ...PHONE, source: squashed })).toBe('block')
  })

  it('sees a later rule that overrides an earlier one', () => {
    const overridden = `${css}\n.bracket { overflow-x: hidden; }`
    expect(declared('.bracket', 'overflow-x', { source: overridden })).toBe('hidden')
  })

  it('keeps the viewport at device width', () => {
    expect(readFileSync('index.html', 'utf8')).toMatch(
      /<meta name="viewport" content="width=device-width, initial-scale=1.0" \/>/,
    )
  })
})

describe('shared layout (smoke test)', () => {
  it('wraps the header onto rows under 768px', () => {
    expect(declared('.site-nav', 'flex-wrap')).toBe('wrap')
    expect(declared('.site-nav-links', 'flex-wrap')).toBe('wrap')
    expect(declared('.site-nav-actions', 'flex-wrap')).toBe('wrap')
    expect(declared('.site-nav-links', 'flex-basis', UNDER_768)).toBe('100%')
    expect(declared('.site-nav-actions', 'flex-basis', UNDER_768)).toBe('100%')
  })

  it('stacks a sidebar under the main content under 768px', () => {
    expect(declared('.with-sidebar', 'flex-wrap')).toBe('wrap')
    expect(declared('.with-sidebar', 'flex-direction', UNDER_768)).toBe('column')
    // min-width: 0 lets wide content scroll in its own box instead of
    // stretching the column (and the page).
    expect(declared('.with-sidebar > .with-sidebar-main', 'min-width')).toMatch(/^0(px)?$/)
    expect(declared('.site-content', 'min-width')).toMatch(/^0(px)?$/)
  })

  it('makes every link, button and form control at least 44px tall', () => {
    expect(css).toMatch(/--tap:\s*44px;/)
    for (const selector of ['a', 'button', 'input', 'select']) {
      expect(declared(selector, 'min-height')).toBe('var(--tap)')
    }
    // min-height only applies to a link once it isn't display: inline.
    expect(declared('a', 'display')).toBe('inline-flex')
  })

  it('shows a focus ring for keyboard users', () => {
    expect(declared(':focus-visible', 'outline')).toMatch(/2px solid/)
  })
})
