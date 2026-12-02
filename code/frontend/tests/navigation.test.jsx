import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App'

const mockAppFetch = () => {
  global.fetch.mockImplementation(async (input) => {
    const pathname = new URL(String(input), 'http://localhost').pathname
    if (pathname === '/api/v1/auth/status') {
      return globalThis.jsonResponse({ auth_required: true })
    }
    if (pathname === '/api/health') {
      return globalThis.jsonResponse({ status: 'healthy' })
    }
    if (pathname === '/api/v1/sources') {
      return globalThis.jsonResponse([{ id: 1, name: 'Test Source', source_type: 'plex' }])
    }
    if (pathname === '/api/v1/matches') {
      return globalThis.jsonResponse([])
    }
    return globalThis.jsonResponse({})
  })
}

describe('hash routing', () => {
  beforeEach(() => {
    window.history.replaceState({}, '', '/')
    localStorage.setItem('metadatarr_api_key', 'test-key')
    mockAppFetch()
  })

  it('opens the page named in the hash on load', async () => {
    window.location.hash = '#sources'

    render(<App />)

    expect(await screen.findByText('Media Sources')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Movies' })).toBeNull()
  })

  it('writes the hash when a nav button is clicked', async () => {
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: 'Settings' }))

    await waitFor(() => expect(window.location.hash).toBe('#settings'))
  })

  it('falls back to Matches for an unknown hash and leaves it alone', async () => {
    window.location.hash = '#nope'

    render(<App />)

    expect(await screen.findByRole('button', { name: 'Movies' })).toBeTruthy()
    expect(window.location.hash).toBe('#nope')
  })

  it('follows the page when hashchange fires', async () => {
    window.location.hash = '#settings'

    render(<App />)
    expect(await screen.findByText('Settings')).toBeTruthy()

    window.location.hash = '#matches'
    window.dispatchEvent(new HashChangeEvent('hashchange'))

    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Movies' })).toBeTruthy(),
    )
    expect(screen.queryByText('MetaDatarr API Key')).toBeNull()
  })
})