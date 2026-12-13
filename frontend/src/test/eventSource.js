// AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
// in TE-11 (PR #17). Every commit to it is co-authored by Claude. See "AI
// Assistance" in README.md.

import { vi } from 'vitest'

// A stand-in for the browser's EventSource, which jsdom doesn't have. Tests
// drive it: open(), send(type, data), and drop(readyState) for an error.
export class FakeEventSource {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSED = 2
  static instances = []

  constructor(url) {
    this.url = url
    this.readyState = FakeEventSource.CONNECTING
    this.listeners = {}
    this.onopen = null
    this.onerror = null
    FakeEventSource.instances.push(this)
  }

  addEventListener(type, listener) {
    ;(this.listeners[type] ??= []).push(listener)
  }

  close() {
    this.readyState = FakeEventSource.CLOSED
  }

  get closed() {
    return this.readyState === FakeEventSource.CLOSED
  }

  open() {
    this.readyState = FakeEventSource.OPEN
    this.onopen?.()
  }

  send(type, data) {
    const payload = typeof data === 'string' ? data : JSON.stringify(data)
    for (const listener of this.listeners[type] ?? []) listener({ data: payload })
  }

  // CONNECTING: the browser is retrying by itself. CLOSED: it gave up.
  drop(readyState) {
    this.readyState = readyState
    this.onerror?.()
  }
}

export function installFakeEventSource() {
  FakeEventSource.instances = []
  vi.stubGlobal('EventSource', FakeEventSource)
  return FakeEventSource
}

export function latestSource() {
  return FakeEventSource.instances.at(-1)
}

export function setVisibility(state) {
  Object.defineProperty(document, 'visibilityState', { value: state, configurable: true })
  document.dispatchEvent(new Event('visibilitychange'))
}

export function resetVisibility() {
  delete document.visibilityState
}
