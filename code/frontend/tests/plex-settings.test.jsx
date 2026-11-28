import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import PlexSettings from '../src/components/PlexSettings'

const AUTH_URL = 'https://app.plex.tv/auth/?code=test'
const PIN_ID = 'pin-123'

const pathOf = (input) => new URL(String(input), 'http://localhost').pathname

const installRoutes = (options = {}) => {
  const state = { statusLinked: false, ...options }
  let pollCount = 0

  global.fetch.mockImplementation(async (input, init = {}) => {
    const pathname = pathOf(input)
    const method = init.method || 'GET'

    if (pathname === '/api/v1/plex/status' && method === 'GET') {
      return globalThis.jsonResponse({ linked: state.statusLinked })
    }
    if (pathname === '/api/v1/plex/oauth/start' && method === 'POST') {
      return globalThis.jsonResponse({ auth_url: AUTH_URL, pin_id: PIN_ID })
    }
    if (pathname === `/api/v1/plex/oauth/poll/${PIN_ID}` && method === 'GET') {
      pollCount += 1
      return globalThis.jsonResponse({ linked: pollCount >= 2 })
    }
    return globalThis.jsonResponse({})
  })

  return { state, getPollCount: () => pollCount }
}

afterEach(() => {
  vi.useRealTimers()
})

describe('plex settings page', () => {
  it('shows the link button and encrypted-token note when not linked', async () => {
    installRoutes()
    render(<PlexSettings />)

    expect(await screen.findByRole('button', { name: 'Link Plex account' })).toBeTruthy()

    const note = await screen.findByText(/stored encrypted at rest/i)
    expect(note.textContent).toMatch(/never sent back to this browser/i)
  })

  it('starts OAuth, opens the popup, shows the waiting state and fallback link', async () => {
    const openSpy = vi.fn(() => ({}))
    window.open = openSpy
    installRoutes()
    render(<PlexSettings />)

    fireEvent.click(await screen.findByRole('button', { name: 'Link Plex account' }))

    await waitFor(() =>
      expect(openSpy).toHaveBeenCalledWith(AUTH_URL, 'plex-auth', 'width=800,height=700'),
    )

    const startCall = global.fetch.mock.calls.find(
      ([input, init]) =>
        pathOf(input) === '/api/v1/plex/oauth/start' && (init?.method || 'GET') === 'POST',
    )
    expect(startCall).toBeTruthy()

    expect(await screen.findByText('Waiting for Plex…')).toBeTruthy()

    const fallback = await screen.findByRole('link', { name: 'Open the Plex authorization page' })
    expect(fallback.getAttribute('href')).toBe(AUTH_URL)
    expect(fallback.getAttribute('target')).toBe('_blank')
  })

  it('shows a popup-blocked error and keeps the fallback link when window.open returns null', async () => {
    window.open = vi.fn(() => null)
    installRoutes()
    render(<PlexSettings />)

    fireEvent.click(await screen.findByRole('button', { name: 'Link Plex account' }))

    expect(await screen.findByText(/blocked the Plex sign-in window/i)).toBeTruthy()

    const fallback = await screen.findByRole('link', { name: 'Open the Plex authorization page' })
    expect(fallback.getAttribute('href')).toBe(AUTH_URL)
  })

  it('advances the poll loop with fake timers and shows the linked state on success', async () => {
    vi.useFakeTimers()
    const { state, getPollCount } = installRoutes()
    window.open = vi.fn(() => ({}))
    render(<PlexSettings />)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })

    fireEvent.click(screen.getByRole('button', { name: 'Link Plex account' }))

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(window.open).toHaveBeenCalled()

    // First poll returns { linked: false }.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000)
    })
    expect(getPollCount()).toBe(1)

    // Second poll returns { linked: true }; the re-fetched status reports linked.
    state.statusLinked = true
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000)
    })

    expect(screen.getAllByText('Plex account linked.').length).toBeGreaterThan(0)
    expect(screen.getByText('Linked')).toBeTruthy()
    expect(getPollCount()).toBe(2)

    // Polling stopped: advancing further makes no additional requests.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10000)
    })
    expect(getPollCount()).toBe(2)
  })

  it('stops polling and state updates after unmount', async () => {
    vi.useFakeTimers()
    const { getPollCount } = installRoutes()
    window.open = vi.fn(() => ({}))
    const { unmount } = render(<PlexSettings />)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })

    fireEvent.click(screen.getByRole('button', { name: 'Link Plex account' }))

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000)
    })

    const pollsAtUnmount = getPollCount()
    const callsAtUnmount = global.fetch.mock.calls.length

    unmount()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10000)
    })

    expect(getPollCount()).toBe(pollsAtUnmount)
    expect(global.fetch.mock.calls.length).toBe(callsAtUnmount)
  })
})