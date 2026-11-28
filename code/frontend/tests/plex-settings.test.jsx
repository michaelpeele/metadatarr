import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import PlexSettings from '../src/components/PlexSettings'

const AUTH_URL = 'https://app.plex.tv/auth/?code=test'
const PIN_ID = 'pin-123'

const SERVERS = [
  {
    server_id: 'srv-local',
    name: 'Local Server',
    connections: [{ uri: 'http://10.0.0.5:32400', local: true, relay: false }],
  },
  {
    server_id: 'srv-remote',
    name: 'Remote Server',
    connections: [{ uri: 'https://remote.example:32400', local: false, relay: false }],
  },
]

const pathOf = (input) => new URL(String(input), 'http://localhost').pathname

const installRoutes = (options = {}) => {
  const state = {
    statusLinked: false,
    selectedServer: null,
    servers: SERVERS,
    ...options,
  }
  let pollCount = 0
  const selectCalls = []

  global.fetch.mockImplementation(async (input, init = {}) => {
    const pathname = pathOf(input)
    const method = init.method || 'GET'
    const body = init.body ? JSON.parse(init.body) : null

    if (pathname === '/api/v1/plex/status' && method === 'GET') {
      return globalThis.jsonResponse({
        linked: state.statusLinked,
        selected_server: state.selectedServer,
      })
    }
    if (pathname === '/api/v1/plex/servers' && method === 'GET') {
      return globalThis.jsonResponse({ servers: state.servers })
    }
    if (pathname === '/api/v1/plex/servers/select' && method === 'POST') {
      selectCalls.push(body)
      state.selectedServer = body?.server_id ?? null
      return globalThis.jsonResponse({ selected_server: state.selectedServer })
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

  return {
    state,
    getPollCount: () => pollCount,
    getSelectCalls: () => selectCalls,
  }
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

  it('renders a labeled server picker from discovered servers when linked', async () => {
    installRoutes({ statusLinked: true })
    render(<PlexSettings />)

    const select = await screen.findByLabelText('Plex server')
    const options = Array.from(select.querySelectorAll('option')).map(
      (option) => option.textContent,
    )
    expect(options).toEqual(['Choose a Plex server', 'Local Server', 'Remote Server'])
  })

  it('shows the unset prompt when no server is selected', async () => {
    installRoutes({ statusLinked: true, selectedServer: null })
    render(<PlexSettings />)

    const select = await screen.findByLabelText('Plex server')
    expect(select.value).toBe('')
  })

  it('preselects the persisted server after a reload-style mount', async () => {
    installRoutes({ statusLinked: true, selectedServer: 'srv-remote' })
    render(<PlexSettings />)

    const select = await screen.findByLabelText('Plex server')
    await waitFor(() => expect(select.value).toBe('srv-remote'))
  })

  it('falls back to the unset prompt when the persisted id is no longer discovered', async () => {
    installRoutes({
      statusLinked: true,
      selectedServer: 'srv-removed',
      servers: [SERVERS[0]],
    })
    render(<PlexSettings />)

    const select = await screen.findByLabelText('Plex server')
    await waitFor(() => expect(select.value).toBe(''))
  })

  it('selects a server with its server_id and shows confirmation', async () => {
    const { getSelectCalls } = installRoutes({
      statusLinked: true,
      selectedServer: null,
    })
    render(<PlexSettings />)

    const select = await screen.findByLabelText('Plex server')
    fireEvent.change(select, { target: { value: 'srv-local' } })

    await waitFor(() => expect(getSelectCalls()).toEqual([{ server_id: 'srv-local' }]))
    expect(await screen.findByText('Plex server updated.')).toBeTruthy()
  })
})