// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-11 (PR #17). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  installFakeEventSource,
  latestSource,
  resetVisibility,
  setVisibility,
} from './test/eventSource.js'
import { RECONNECTING_GRACE_MS, RETRY_DELAYS_MS, useLiveUpdates } from './useLiveUpdates.js'

let Fake

beforeEach(() => {
  vi.useFakeTimers()
  Fake = installFakeEventSource()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  resetVisibility()
})

function subscribe({ id = 'abc123', enabled = true } = {}) {
  const onSnapshot = vi.fn()
  const hook = renderHook((props) => useLiveUpdates(props.id, props.enabled, onSnapshot), {
    initialProps: { id, enabled },
  })
  return { ...hook, onSnapshot }
}

describe('useLiveUpdates', () => {
  it("opens the tournament's stream and reports live once it connects", () => {
    const { result } = subscribe({ id: 'a b' })

    expect(Fake.instances).toHaveLength(1)
    expect(latestSource().url).toBe('/api/tournaments/a%20b/live')
    expect(result.current).toBe('connecting')
    act(() => latestSource().open())
    expect(result.current).toBe('live')
  })

  it('does nothing until enabled', () => {
    const { rerender } = subscribe({ enabled: false })
    expect(Fake.instances).toHaveLength(0)

    rerender({ id: 'abc123', enabled: true })
    expect(Fake.instances).toHaveLength(1)
  })

  it('passes each snapshot on, and ignores one that is not JSON', () => {
    const { onSnapshot } = subscribe()
    act(() => {
      latestSource().open()
      latestSource().send('snapshot', { tournament: { name: 'New' } })
      latestSource().send('snapshot', 'not json{')
    })

    expect(onSnapshot).toHaveBeenCalledTimes(1)
    expect(onSnapshot).toHaveBeenCalledWith({ tournament: { name: 'New' } })
  })

  it("doesn't flicker when the browser reconnects after the server ends a stream", () => {
    const { result } = subscribe()
    act(() => latestSource().open())

    act(() => {
      latestSource().drop(Fake.CONNECTING)
      vi.advanceTimersByTime(RECONNECTING_GRACE_MS - 1)
    })
    expect(result.current).toBe('live')
    act(() => {
      latestSource().open()
      vi.advanceTimersByTime(RECONNECTING_GRACE_MS)
    })
    expect(result.current).toBe('live')
    expect(Fake.instances).toHaveLength(1)
  })

  it('says it is reconnecting when the browser takes too long', () => {
    const { result } = subscribe()
    act(() => latestSource().open())

    act(() => {
      latestSource().drop(Fake.CONNECTING)
      vi.advanceTimersByTime(RECONNECTING_GRACE_MS)
    })
    expect(result.current).toBe('reconnecting')
    act(() => latestSource().open())
    expect(result.current).toBe('live')
  })

  it('retries with a growing delay when the server refuses the stream', () => {
    const { result } = subscribe()
    const first = latestSource()

    act(() => first.drop(Fake.CLOSED))
    expect(result.current).toBe('reconnecting')
    expect(first.closed).toBe(true)
    act(() => vi.advanceTimersByTime(RETRY_DELAYS_MS[0] - 1))
    expect(Fake.instances).toHaveLength(1)
    act(() => vi.advanceTimersByTime(1))
    expect(Fake.instances).toHaveLength(2)

    act(() => latestSource().drop(Fake.CLOSED))
    act(() => vi.advanceTimersByTime(RETRY_DELAYS_MS[0]))
    expect(Fake.instances).toHaveLength(2)
    act(() => vi.advanceTimersByTime(RETRY_DELAYS_MS[1] - RETRY_DELAYS_MS[0]))
    expect(Fake.instances).toHaveLength(3)

    act(() => latestSource().open())
    expect(result.current).toBe('live')
    // A success resets the delay.
    act(() => latestSource().drop(Fake.CLOSED))
    act(() => vi.advanceTimersByTime(RETRY_DELAYS_MS[0]))
    expect(Fake.instances).toHaveLength(4)
  })

  it('keeps retrying at the longest delay', () => {
    subscribe()
    for (let i = 0; i < RETRY_DELAYS_MS.length + 2; i += 1) {
      act(() => latestSource().drop(Fake.CLOSED))
      act(() => vi.runOnlyPendingTimers())
    }
    const count = Fake.instances.length
    act(() => latestSource().drop(Fake.CLOSED))
    act(() => vi.advanceTimersByTime(RETRY_DELAYS_MS.at(-1) - 1))
    expect(Fake.instances).toHaveLength(count)
    act(() => vi.advanceTimersByTime(1))
    expect(Fake.instances).toHaveLength(count + 1)
  })

  it('closes the stream while the tab is hidden and reopens it when shown', () => {
    const { result } = subscribe()
    const first = latestSource()
    act(() => first.open())

    act(() => setVisibility('hidden'))
    expect(first.closed).toBe(true)
    expect(result.current).toBe('paused')
    act(() => vi.advanceTimersByTime(120000))
    expect(Fake.instances).toHaveLength(1)

    act(() => setVisibility('visible'))
    expect(Fake.instances).toHaveLength(2)
    expect(result.current).toBe('connecting')
    act(() => latestSource().open())
    expect(result.current).toBe('live')
  })

  it("doesn't retry a refused stream while the tab is hidden", () => {
    subscribe()
    act(() => latestSource().drop(Fake.CLOSED))
    act(() => setVisibility('hidden'))
    act(() => vi.advanceTimersByTime(120000))
    expect(Fake.instances).toHaveLength(1)
  })

  it('closes the stream on unmount and when the tournament changes', () => {
    const { rerender, unmount } = subscribe()
    const first = latestSource()

    rerender({ id: 'other', enabled: true })
    expect(first.closed).toBe(true)
    expect(latestSource().url).toBe('/api/tournaments/other/live')

    const second = latestSource()
    unmount()
    expect(second.closed).toBe(true)
    act(() => vi.advanceTimersByTime(120000))
    expect(Fake.instances).toHaveLength(2)
  })

  it('reports unsupported, and does nothing, without EventSource', () => {
    vi.stubGlobal('EventSource', undefined)
    const { result } = subscribe()
    expect(result.current).toBe('unsupported')
  })
})
