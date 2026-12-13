// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-11 (PR #17). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { useEffect, useRef, useState } from 'react'

// How long a dropped stream may take to come back before the page says it's
// reconnecting. The server ends every stream after about 45 seconds and the
// browser reconnects within a couple of seconds, which shouldn't flicker.
export const RECONNECTING_GRACE_MS = 5000
// If the server refuses a stream (an error status, such as 503 when an
// instance has too many open), EventSource gives up; this hook tries again
// after these delays, the last one repeating.
export const RETRY_DELAYS_MS = [5000, 15000, 30000, 60000]

export function liveUpdatesPath(id) {
  return `/api/tournaments/${encodeURIComponent(id)}/live`
}

// Subscribes to the tournament's Server-Sent Events stream (TE-11) while
// `enabled`, calling onSnapshot with each new public snapshot (the same shape
// as getPublicView). Returns the connection state:
//   'connecting' | 'live' | 'reconnecting' | 'paused' | 'unsupported'.
// The page works without it: if the stream never connects, it keeps showing
// what it loaded. While the tab is hidden the stream is closed, so a
// forgotten tab doesn't keep the server and database awake.
export function useLiveUpdates(id, enabled, onSnapshot) {
  const [state, setState] = useState(() =>
    typeof EventSource === 'undefined' ? 'unsupported' : 'connecting',
  )
  const onSnapshotRef = useRef(onSnapshot)
  useEffect(() => {
    onSnapshotRef.current = onSnapshot
  })

  useEffect(() => {
    if (!enabled || typeof EventSource === 'undefined') return undefined
    let source = null
    let graceTimer = null
    let retryTimer = null
    let failures = 0
    let stopped = false

    const clearTimers = () => {
      clearTimeout(graceTimer)
      clearTimeout(retryTimer)
      graceTimer = null
      retryTimer = null
    }

    const close = () => {
      if (source) source.close()
      source = null
    }

    const open = () => {
      close()
      clearTimers()
      if (document.visibilityState === 'hidden') {
        setState('paused')
        return
      }
      const es = new EventSource(liveUpdatesPath(id))
      source = es
      es.onopen = () => {
        failures = 0
        clearTimeout(graceTimer)
        graceTimer = null
        setState('live')
      }
      es.addEventListener('snapshot', (event) => {
        let data
        try {
          data = JSON.parse(event.data)
        } catch {
          return
        }
        onSnapshotRef.current(data)
      })
      es.onerror = () => {
        if (stopped || source !== es) return
        if (es.readyState === EventSource.CLOSED) {
          // The browser won't retry after an error response: do it here.
          close()
          setState('reconnecting')
          const delay = RETRY_DELAYS_MS[Math.min(failures, RETRY_DELAYS_MS.length - 1)]
          failures += 1
          clearTimeout(retryTimer)
          retryTimer = setTimeout(open, delay)
          return
        }
        // CONNECTING: the browser is reconnecting by itself, as it does
        // every time the server ends a stream.
        if (graceTimer === null) {
          graceTimer = setTimeout(() => {
            graceTimer = null
            setState('reconnecting')
          }, RECONNECTING_GRACE_MS)
        }
      }
    }

    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        close()
        clearTimers()
        setState('paused')
      } else if (source === null) {
        failures = 0
        setState('connecting')
        open()
      }
    }

    open()
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      stopped = true
      document.removeEventListener('visibilitychange', onVisibilityChange)
      clearTimers()
      close()
    }
  }, [id, enabled])

  return state
}
