// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-76 (PR #15). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { useEffect } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'

const MAIN_CONTENT_ID = 'main-content'

// Scrolls to and focuses the element a link like /#formats points at. React
// Router changes the URL without the browser's own jump to the anchor.
// Fragments with "=" are skipped: the organizer page keeps its token there
// (#token=...), and it is never an element id.
function useScrollToHash() {
  const { hash, key } = useLocation()
  useEffect(() => {
    const id = hash.slice(1)
    if (!id || id.includes('=')) return
    const target = document.getElementById(id)
    if (!target) return
    target.scrollIntoView?.()
    target.focus?.({ preventScroll: true })
    // key: clicking the same link again (same hash) scrolls again.
  }, [hash, key])
}

// The skip link moves focus without touching the URL. A plain #main-content
// link would replace the organizer page's #token=... and lose access.
function skipToContent(event) {
  event.preventDefault()
  document.getElementById(MAIN_CONTENT_ID)?.focus()
}

function Logo() {
  return (
    <svg
      className="site-logo-mark"
      width="26"
      height="26"
      viewBox="0 0 26 26"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M3 5h6v6H3M3 15h6v6H3M9 8h4v10H9M13 13h10" />
    </svg>
  )
}

// Header and footer shared by every page. The page itself renders its <main>
// inside the outlet.
export default function SiteLayout() {
  useScrollToHash()
  return (
    <div className="site">
      <a className="skip-link" href={`#${MAIN_CONTENT_ID}`} onClick={skipToContent}>
        Skip to main content
      </a>
      <header className="site-header">
        <nav className="site-nav" aria-label="Main">
          <Link to="/" className="site-logo">
            <Logo />
            Tournament Engine
          </Link>
          <div className="site-nav-links">
            <Link to="/#browse">Browse</Link>
            <Link to="/#formats">Formats</Link>
            <NavLink to="/dashboard">Organizer dashboard</NavLink>
          </div>
          <div className="site-nav-actions">
            <Link to="/#join" className="button-link secondary">
              Join with code
            </Link>
            <NavLink to="/create" className="button-link">
              Create tournament
            </NavLink>
          </div>
        </nav>
      </header>
      <div id={MAIN_CONTENT_ID} className="site-content" tabIndex={-1}>
        <Outlet />
      </div>
      <footer className="site-footer">
        <div className="site-footer-inner">
          <span>Tournament Engine &middot; Modern Technologies final project</span>
          <span>FastAPI &middot; React &middot; PostgreSQL &middot; Docker &middot; Cloud Run</span>
        </div>
      </footer>
    </div>
  )
}
