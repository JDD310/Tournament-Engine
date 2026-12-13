// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-12 (PR #18). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { useMemo, useState } from 'react'
import { QUIET_ZONE, qrCanvas, qrModules, qrPath, slugify } from '../qr.js'

// The downloaded PNG is about this many pixels square: sharp when printed
// up to roughly 10 cm (4 in) wide at 300 dpi.
const DOWNLOAD_PIXELS = 1200

// The organizer's share panel: the public link with a Copy button, and a QR
// code of the same link that can be downloaded as a PNG for printing.
export default function ShareCard({ publicUrl, tournamentName, visibility }) {
  const modules = useMemo(() => qrModules(publicUrl), [publicUrl])
  const units = modules.length + 2 * QUIET_ZONE
  const [copyStatus, setCopyStatus] = useState(null)
  const [downloadError, setDownloadError] = useState(null)

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(publicUrl)
      setCopyStatus('Link copied.')
    } catch {
      // No clipboard access (an older browser, or permission refused).
      setCopyStatus("Couldn't copy the link. Select it above and copy it instead.")
    }
  }

  function handleDownload() {
    setDownloadError(null)
    const canvas = qrCanvas(modules, Math.ceil(DOWNLOAD_PIXELS / units))
    if (!canvas) {
      setDownloadError("This browser couldn't create the image.")
      return
    }
    const link = document.createElement('a')
    link.href = canvas.toDataURL('image/png')
    link.download = `${slugify(tournamentName)}-qr.png`
    document.body.appendChild(link)
    link.click()
    link.remove()
  }

  return (
    <section className="share-card" aria-labelledby="share-title">
      <h2 id="share-title">Share</h2>
      <p className="muted">
        {visibility === 'public'
          ? 'Anyone can find this tournament on the home page, or open it with this link.'
          : "This tournament isn't listed on the home page. Only people with this link can open it."}
      </p>
      <p>
        <strong>Public link</strong>
        <br />
        <a className="link-value" href={publicUrl} data-testid="public-url">
          {publicUrl}
        </a>
      </p>
      <div className="share-actions">
        <button type="button" className="secondary" onClick={handleCopy}>
          Copy link
        </button>
        <button type="button" className="secondary" onClick={handleDownload}>
          Download QR code
        </button>
      </div>
      <p role="status" className="share-status">
        {copyStatus}
      </p>
      {downloadError && (
        <p role="alert" className="form-error">
          {downloadError}
        </p>
      )}
      <svg
        className="qr-code"
        viewBox={`0 0 ${units} ${units}`}
        role="img"
        aria-label={`QR code that opens ${publicUrl}`}
        shapeRendering="crispEdges"
        data-testid="qr-code"
      >
        <rect width={units} height={units} fill="#ffffff" />
        <path d={qrPath(modules)} fill="#000000" />
      </svg>
    </section>
  )
}
