// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import qrcode from 'qrcode-generator'

// Light modules around the code. The QR spec asks for at least 4; scanners
// struggle without it, especially on a dark page or a printed sheet.
export const QUIET_ZONE = 4

// The QR code for `text` as rows of booleans (true = dark module), without
// the quiet zone. Error correction M (~15%) survives a crease or a smudge on
// a printed sheet and keeps short URLs at a small, easily scanned size.
export function qrModules(text) {
  const qr = qrcode(0, 'M')
  qr.addData(text)
  qr.make()
  const size = qr.getModuleCount()
  return Array.from({ length: size }, (_, row) =>
    Array.from({ length: size }, (_, col) => qr.isDark(row, col)),
  )
}

// One SVG path covering every dark module, offset by the quiet zone, for a
// viewBox of (size + 2 * QUIET_ZONE) units square.
export function qrPath(modules) {
  const parts = []
  modules.forEach((row, y) =>
    row.forEach((dark, x) => {
      if (dark) parts.push(`M${x + QUIET_ZONE} ${y + QUIET_ZONE}h1v1h-1z`)
    }),
  )
  return parts.join('')
}

// Draws the code black on white, `scale` pixels per module, and returns the
// canvas, or null if the browser can't draw (e.g. canvas is blocked).
export function qrCanvas(modules, scale) {
  const units = modules.length + 2 * QUIET_ZONE
  const canvas = document.createElement('canvas')
  canvas.width = units * scale
  canvas.height = units * scale
  const context = canvas.getContext('2d')
  if (!context) return null
  context.fillStyle = '#ffffff'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.fillStyle = '#000000'
  modules.forEach((row, y) =>
    row.forEach((dark, x) => {
      if (dark) {
        context.fillRect((x + QUIET_ZONE) * scale, (y + QUIET_ZONE) * scale, scale, scale)
      }
    }),
  )
  return canvas
}

// A filename-safe version of the tournament name, e.g. "friday-night-smash".
export function slugify(name) {
  const slug = name
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
    .replace(/-+$/, '')
  return slug || 'tournament'
}
