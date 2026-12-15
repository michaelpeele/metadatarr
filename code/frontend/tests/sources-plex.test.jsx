import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import SourcesPage from '../src/pages/SourcesPage'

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
const requestWith = (pathname, method = 'GET') =>
  global.fetch.mock.calls.find(
    ([input, init]) =>
      pathOf(input) === pathname && (init?.method || 'GET') === method,
  )

const installRoutes = (options = {}) => {
  const state = {
    linked: false,
    selectedServer: null,
    servers: SERVERS,
    ...options,
  }
  const createdSources = []
  const selectCalls = []

  global.fetch.mockImplementation(async (input, init = {}) => {
    const pathname = pathOf(input)
    const method = init.method || 'GET'
    const body = init.body ? JSON.parse(init.body) : null

    if (pathname === '/api/v1/sources' && method === 'GET') {
      return globalThis.jsonResponse([])
    }
    if (pathname === '/api/v1/sources' && method === 'POST') {
      createdSources.push(body)
      return globalThis.jsonResponse({ id: 1, ...body }, 201)
    }
    if (pathname === '/api/v1/plex/status' && method === 'GET') {
      return globalThis.jsonResponse({
        linked: state.linked,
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
      return globalThis.jsonResponse({ linked: true })
    }
    return globalThis.jsonResponse({})
  })

  return {
    state,
    createdSources,
    selectCalls,
  }
}

const openAddModal = async () => {
  render(<SourcesPage />)
  fireEvent.click(await screen.findByRole('button', { name: 'Add Source' }))
}

describe('add source with Plex OAuth', () => {
  it('offers the Plex link flow instead of API URL and token fields', async () => {
    installRoutes({ linked: false })
    await openAddModal()

    expect(await screen.findByRole('button', { name: 'Link Plex account' })).toBeTruthy()
    expect(screen.getByText(/No API\s+URL or token to paste/)).toBeTruthy()

    expect(screen.queryByPlaceholderText('http://plex.local:32400')).toBeNull()
    expect(screen.queryByPlaceholderText('X-Plex-Token')).toBeNull()
    expect(screen.queryByText('API URL')).toBeNull()
    expect(screen.queryByText('Plex API Token')).toBeNull()

    // The media path is still required because sources scan the filesystem.
    expect(screen.getByPlaceholderText('/media/movies')).toBeTruthy()
  })

  it('starts Plex OAuth and opens the sign-in window', async () => {
    const openSpy = vi.fn(() => ({}))
    window.open = openSpy
    installRoutes({ linked: false })
    await openAddModal()

    fireEvent.click(await screen.findByRole('button', { name: 'Link Plex account' }))

    await waitFor(() => expect(openSpy).toHaveBeenCalledWith(
      AUTH_URL,
      'plex-auth',
      'width=800,height=700',
    ))
    expect(requestWith('/api/v1/plex/oauth/start', 'POST')).toBeTruthy()
    expect(await screen.findByText('Waiting for Plex…')).toBeTruthy()
  })

  it('picks the linked Plex server and creates a plex source', async () => {
    const { selectCalls, createdSources } = installRoutes({
      linked: true,
      selectedServer: 'srv-remote',
    })
    await openAddModal()

    const select = await screen.findByLabelText('Plex server')
    const options = Array.from(select.querySelectorAll('option')).map(
      (option) => option.textContent,
    )
    expect(options).toEqual(['Choose a Plex server', 'Local Server', 'Remote Server'])
    await waitFor(() => expect(select.value).toBe('srv-remote'))

    fireEvent.change(select, { target: { value: 'srv-local' } })
    await waitFor(() => expect(selectCalls).toEqual([{ server_id: 'srv-local' }]))

    fireEvent.change(screen.getByPlaceholderText('My Media Server'), {
      target: { value: 'Plex Movies' },
    })
    fireEvent.change(screen.getByPlaceholderText('/media/movies'), {
      target: { value: '/media/movies' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))

    await waitFor(() =>
      expect(createdSources).toEqual([
        { name: 'Plex Movies', source_type: 'plex', base_path: '/media/movies' },
      ]),
    )
  })

  it('requires a media path before saving', async () => {
    const { createdSources } = installRoutes({ linked: true })
    const alertSpy = vi.fn()
    window.alert = alertSpy
    await openAddModal()

    await screen.findByLabelText('Plex server')
    fireEvent.change(screen.getByPlaceholderText('My Media Server'), {
      target: { value: 'No Path' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))

    expect(alertSpy).toHaveBeenCalledWith('Media path is required')
    expect(createdSources).toEqual([])
  })

  it('hides the Plex section for other source types', async () => {
    installRoutes({ linked: true })
    await openAddModal()

    expect(await screen.findByLabelText('Plex server')).toBeTruthy()

    fireEvent.change(screen.getByLabelText('Source Type'), {
      target: { value: 'curatarr' },
    })

    expect(screen.queryByLabelText('Plex server')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Link Plex account' })).toBeNull()
  })
})
