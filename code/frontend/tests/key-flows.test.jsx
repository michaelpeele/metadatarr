import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from '../src/App'
import ApiKeySetup from '../src/components/ApiKeySetup'
import SettingsPage from '../src/pages/SettingsPage'
import { getApiKey } from '../src/api'

const pathOf = (input) => new URL(String(input), 'http://localhost').pathname
const requestWith = (pathname, method = 'GET') =>
  global.fetch.mock.calls.find(
    ([input, init]) =>
      pathOf(input) === pathname && (init?.method || 'GET') === method,
  )

describe('API key flows', () => {
  it('accepts a valid key and stores the trimmed value', async () => {
    global.fetch.mockImplementation(async () => globalThis.jsonResponse({ active: true }))
    const onKeySet = vi.fn()

    render(<ApiKeySetup onKeySet={onKeySet} />)
    fireEvent.change(screen.getByPlaceholderText('Enter your API key'), {
      target: { value: '  valid-key  ' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))

    await waitFor(() => expect(onKeySet).toHaveBeenCalledTimes(1))
    expect(getApiKey()).toBe('valid-key')
    expect(requestWith('/api/v1/auth/keys/status')).toBeTruthy()
  })

  it('rejects an invalid key without storing it', async () => {
    global.fetch.mockImplementation(async () => globalThis.jsonResponse({ active: false }))
    const onKeySet = vi.fn()

    render(<ApiKeySetup onKeySet={onKeySet} />)
    fireEvent.change(screen.getByPlaceholderText('Enter your API key'), {
      target: { value: 'bad-key' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))

    expect(
      await screen.findByText('Invalid API key. Please check your key and try again.'),
    ).toBeTruthy()
    expect(onKeySet).not.toHaveBeenCalled()
    expect(getApiKey()).toBeNull()
  })

  it('generate, rotate, and revoke update the stored key', async () => {
    global.fetch.mockImplementation(async (input, init = {}) => {
      const pathname = pathOf(input)
      const method = init.method || 'GET'

      if (pathname === '/api/v1/settings' && method === 'GET') {
        return globalThis.jsonResponse({
          tmdb_api_key: 'tmdb*************mnop',
          cache_ttl_days: 30,
          image_cache_enabled: true,
        })
      }
      if (pathname === '/api/v1/auth/keys/status' && method === 'GET') {
        const authorization = init.headers?.Authorization || ''
        const key = authorization.replace('Bearer ', '')
        return globalThis.jsonResponse({
          active: true,
          prefix: key.slice(0, 16),
          created_at: '2026-01-01T00:00:00Z',
          last_used_at: '2026-01-02T00:00:00Z',
        })
      }
      if (pathname === '/api/v1/auth/keys' && method === 'POST') {
        return globalThis.jsonResponse({ key: 'generated-key', prefix: 'generated-key'.slice(0, 16) }, 201)
      }
      if (pathname === '/api/v1/auth/keys/rotate' && method === 'POST') {
        return globalThis.jsonResponse({ key: 'rotated-key', prefix: 'rotated-key'.slice(0, 16) })
      }
      if (pathname === '/api/v1/auth/keys' && method === 'DELETE') {
        return globalThis.jsonResponse(null, 204)
      }
      return globalThis.jsonResponse({})
    })

    localStorage.setItem('metadatarr_api_key', 'original-key')
    const onApiKeyCleared = vi.fn()
    render(<SettingsPage onApiKeyCleared={onApiKeyCleared} />)

    expect(await screen.findByText('Active')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Generate New Key/ }))
    await waitFor(() => expect(getApiKey()).toBe('generated-key'))
    expect(
      screen.getByText(/New MetaDatarr API key generated/),
    ).toBeTruthy()
    expect(window.confirm).toHaveBeenCalledWith(
      'Generate a new MetaDatarr API key? The current key will be revoked immediately.',
    )

    fireEvent.click(screen.getByRole('button', { name: /Rotate/ }))
    await waitFor(() => expect(getApiKey()).toBe('rotated-key'))
    expect(requestWith('/api/v1/auth/keys/rotate', 'POST')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Revoke/ }))
    await waitFor(() => expect(onApiKeyCleared).toHaveBeenCalledTimes(1))
    expect(getApiKey()).toBeNull()
    expect(requestWith('/api/v1/auth/keys', 'DELETE')).toBeTruthy()
  })

  it('returns to setup when a protected request reports 401', async () => {
    global.fetch.mockImplementation(async (input) => {
      const pathname = pathOf(input)
      if (pathname === '/api/v1/auth/status') {
        return globalThis.jsonResponse({ auth_required: true })
      }
      if (pathname === '/api/health') {
        return globalThis.jsonResponse({ status: 'healthy', service: 'MetaDatarr' })
      }
      if (pathname === '/api/v1/sources') {
        return globalThis.jsonResponse({ detail: 'Invalid or revoked API key' }, 401)
      }
      return globalThis.jsonResponse({})
    })

    localStorage.setItem('metadatarr_api_key', 'stale-key')
    render(<App />)

    expect(
      await screen.findByText('Enter your MetaDatarr API key to continue'),
    ).toBeTruthy()
    expect(getApiKey()).toBeNull()
  })

  it('bootstraps the API key from a ?key= link and strips it from the URL', async () => {
    global.fetch.mockImplementation(async (input) => {
      const pathname = pathOf(input)
      if (pathname === '/api/v1/auth/status') {
        return globalThis.jsonResponse({ auth_required: true })
      }
      return globalThis.jsonResponse([])
    })
    window.history.replaceState({}, '', '/?key=abc&foo=bar#section')

    render(<App />)

    await waitFor(() => expect(getApiKey()).toBe('abc'))
    expect(window.location.search).not.toContain('key')
    expect(window.location.search).toContain('foo=bar')
    expect(window.location.hash).toBe('#section')
    expect(screen.queryByPlaceholderText('Enter your API key')).toBeNull()

    window.history.replaceState({}, '', '/')
  })

  it('renders the setup screen when no key is provided', async () => {
    global.fetch.mockImplementation(async (input) => {
      const pathname = pathOf(input)
      if (pathname === '/api/v1/auth/status') {
        return globalThis.jsonResponse({ auth_required: true })
      }
      return globalThis.jsonResponse([])
    })
    window.history.replaceState({}, '', '/')

    render(<App />)

    expect(await screen.findByPlaceholderText('Enter your API key')).toBeTruthy()
    expect(getApiKey()).toBeNull()
  })

  it('skips the setup screen when auth is disabled', async () => {
    global.fetch.mockImplementation(async (input) => {
      const pathname = pathOf(input)
      if (pathname === '/api/v1/auth/status') {
        return globalThis.jsonResponse({ auth_required: false, api_required: false })
      }
      if (pathname === '/api/health') {
        return globalThis.jsonResponse({ status: 'healthy', service: 'MetaDatarr' })
      }
      return globalThis.jsonResponse([])
    })
    window.history.replaceState({}, '', '/')

    render(<App />)

    await waitFor(() => expect(screen.queryByPlaceholderText('Enter your API key')).toBeNull())
    expect(screen.getByText('Auth disabled')).toBeTruthy()
  })

  it('asks for a username and password when UI login is configured', async () => {
    let signedIn = false
    global.fetch.mockImplementation(async (input, init = {}) => {
      const pathname = pathOf(input)
      const method = init.method || 'GET'
      if (pathname === '/api/v1/auth/status') {
        return globalThis.jsonResponse({
          auth_required: !signedIn,
          api_required: true,
          login_required: true,
          authenticated: signedIn,
        })
      }
      if (pathname === '/api/v1/auth/login' && method === 'POST') {
        signedIn = true
        return globalThis.jsonResponse({ authenticated: true })
      }
      if (pathname === '/api/health') {
        return globalThis.jsonResponse({ status: 'healthy', service: 'MetaDatarr' })
      }
      return globalThis.jsonResponse([])
    })
    window.history.replaceState({}, '', '/')

    render(<App />)

    fireEvent.change(await screen.findByLabelText('Username'), {
      target: { value: 'admin' },
    })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret' } })
    fireEvent.click(screen.getByRole('button', { name: /Sign in/ }))

    await waitFor(() => expect(requestWith('/api/v1/auth/login', 'POST')).toBeTruthy())
    await waitFor(() => expect(screen.queryByLabelText('Password')).toBeNull())
    expect(screen.queryByPlaceholderText('Enter your API key')).toBeNull()
  })
})
