// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-76 (PR #15), TE-12 (PR #18). Every commit to it is co-authored by
// Claude. See "AI Assistance" in README.md.

import { Link } from 'react-router-dom'
import PublicTournamentList from '../components/PublicTournamentList.jsx'

// A short home page so the header's Browse, Formats and Join with code links
// have somewhere to land. The full hero, format cards and directory are
// TE-77, TE-78 and TE-79; this page only says what exists today. The
// public tournament list is TE-12's basic version of the directory.
export default function HomePage() {
  return (
    <main className="home">
      <section className="home-hero" aria-labelledby="home-title">
        <p className="eyebrow">Single elimination &middot; Swiss</p>
        <h1 id="home-title">Run the bracket. Everyone follows along.</h1>
        <p className="home-lead">
          Create a tournament, add teams and report scores. Tournament Engine handles seeding, Swiss
          pairings and advancement, and every event gets a public page you share with a link.
        </p>
        <p>
          <Link to="/create" className="button-link">
            Start a tournament
          </Link>
        </p>
      </section>

      <section id="formats" className="home-section" tabIndex={-1} aria-labelledby="formats-title">
        <h2 id="formats-title">Formats</h2>
        <ul className="card-grid">
          <li className="card">
            <h3>Single elimination</h3>
            <p className="muted">
              Seeded bracket with automatic byes. Lose once and you&apos;re out.
            </p>
          </li>
          <li className="card card-accent">
            <h3>Swiss</h3>
            <p className="muted">
              Teams with the same record play each round, avoiding rematches where possible, until
              they reach the wins to advance or the losses to be eliminated. Ties break on Buchholz.
            </p>
          </li>
        </ul>
      </section>

      <section id="browse" className="home-section" tabIndex={-1} aria-labelledby="browse-title">
        <h2 id="browse-title">Public tournaments</h2>
        <PublicTournamentList />
      </section>

      <section id="join" className="home-section" tabIndex={-1} aria-labelledby="join-title">
        <h2 id="join-title">Join with a code</h2>
        <p className="muted">
          Tournament codes aren&apos;t available yet. Open the tournament&apos;s link instead: it
          looks like <span className="code">/t/AbC123xy</span> after this site&apos;s address.
        </p>
      </section>
    </main>
  )
}
