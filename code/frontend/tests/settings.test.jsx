import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import SettingsPage from '../src/pages/SettingsPage'

const pathOf = (input) => new URL(String(input), 'http://localhost').pathname
const patchBody = () => {
  const call = global.fetch.mock.calls.find(
    ([input, init]) =>
      pathOf(input) === '/api/v1/settings' && (init?.method || 'GET') === 'PATCH',
  )
  return call ? JSON.parse(call[1].body) : null
}

const installRoutes = (importStatuses = []) => {
  const queuedStatuses = [...importStatuses]
  global.fetch.mockImplementation(async (input, init = {}) => {
    const pathname = pathOf(input)
    const method = init.method || 'GET'

    if (pathname === '/api/v1/import/status' && method === 'GET') {
      return globalThis.jsonResponse(queuedStatuses.shift() || {
        job_id: null, state: 'idle', running: false, phase: 'idle',
        total: 0, cached: 0, skipped: 0, failed: 0,
        started_at: null, finished_at: null, last_error: null,
      })
    }
    if (pathname === '/api/v1/import/start' && method === 'POST') {
      return globalThis.jsonResponse({
        job_id: 'job-1', state: 'running', running: true, phase: 'starting',
        total: 0, cached: 0, skipped: 0, failed: 0,
        started_at: '2026-01-01T00:00:00Z', finished_at: null, last_error: null,
      }, 202)
    }

    if (pathname === '/api/v1/settings' && method === 'GET') {
      return globalThis.jsonResponse({
        tmdb_api_key: 'tmdb*************mnop',
        cache_ttl_days: 30,
        image_cache_enabled: true,
        enabled_providers: ['tmdb', 'tvdb', 'omdb', 'anilist'],
      })
    }
    if (pathname === '/api/v1/auth/keys/status') {
      return globalThis.jsonResponse({
        active: true,
        prefix: 'abcdefgh12345678',
        created_at: '2026-01-01T00:00:00Z',
        last_used_at: '2026-01-02T00:00:00Z',
      })
    }
    if (pathname === '/api/v1/settings' && method === 'PATCH') {
      return globalThis.jsonResponse(JSON.parse(init.body))
    }
    if (pathname === '/api/v1/settings/cache/cleanup' && method === 'POST') {
      return globalThis.jsonResponse({ deleted_count: 7 })
    }
    if (pathname === '/api/v1/settings/cache/stats' && method === 'GET') {
      return globalThis.jsonResponse({
        metadata_entries: 12,
        image_entries: 4,
        search_entries: 2,
        expired_entries: 1,
        hits: 30,
        misses: 10,
        hit_rate: 0.75,
        db_size_bytes: 2048,
      })
    }
    if (pathname === '/api/v1/settings/cache/purge' && method === 'POST') {
      return globalThis.jsonResponse({
        deleted_count: 18,
        deleted_metadata: 12,
        deleted_images: 4,
        deleted_searches: 2,
        deleted_access: 0,
      })
    }
    if (pathname === '/api/v1/settings/providers/tmdb/test' && method === 'POST') {
      return globalThis.jsonResponse({ provider: 'tmdb', ok: true })
    }
    if (pathname === '/api/v1/auth/keys' && method === 'POST') {
      return globalThis.jsonResponse({ key: 'new-generated-key', prefix: 'new-generated-key'.slice(0, 16) }, 201)
    }
    if (pathname === '/api/v1/auth/keys/rotate' && method === 'POST') {
      return globalThis.jsonResponse({ key: 'new-rotated-key', prefix: 'new-rotated-key'.slice(0, 16) })
    }
    if (pathname === '/api/v1/auth/keys' && method === 'DELETE') {
      return globalThis.jsonResponse(null, 204)
    }
    return globalThis.jsonResponse({})
  })
}

describe('settings page', () => {
  it('omits the masked provider key when saving settings', async () => {
    installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    const keyInput = await screen.findByPlaceholderText('Enter your TMDB API key (v3 auth)')
    expect(keyInput.value).toBe('tmdb*************mnop')
    expect(document.querySelector('input[type="number"]').value).toBe('30')

    fireEvent.click(screen.getByRole('button', { name: 'Save Settings' }))
    await waitFor(() => expect(patchBody()).not.toBeNull())
    expect(patchBody()).toEqual({
      cache_ttl_days: 30,
      image_cache_enabled: true,
      enabled_providers: ['tmdb', 'tvdb', 'omdb', 'anilist'],
    })
    expect(await screen.findByText('Settings saved successfully')).toBeTruthy()
  })

  it('renders enabled provider controls from GET data and persists changes', async () => {
    installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    const tmdb = await screen.findByLabelText('TMDB')
    const tvdb = screen.getByLabelText('TVDB')
    expect(tmdb.checked).toBe(true)
    expect(tvdb.checked).toBe(true)

    fireEvent.click(tvdb)
    expect(tvdb.checked).toBe(false)
    fireEvent.click(screen.getByRole('button', { name: 'Save Settings' }))

    await waitFor(() => expect(patchBody()).not.toBeNull())
    expect(patchBody().enabled_providers).toEqual(['tmdb', 'omdb', 'anilist'])
  })

  it('saves a newly entered TMDB key', async () => {
    installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    fireEvent.change(await screen.findByPlaceholderText('Enter your TMDB API key (v3 auth)'), {
      target: { value: 'tmdb-real-secret-key' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save Settings' }))

    await waitFor(() => expect(patchBody()?.tmdb_api_key).toBe('tmdb-real-secret-key'))
    expect(await screen.findByText('Settings saved successfully')).toBeTruthy()
  })

  it('displays cache cleanup results', async () => {
    installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    expect(await screen.findByText('Cache Management')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Cleanup Cache' }))

    expect(window.confirm).toHaveBeenCalledWith('Clean up expired cache entries?')
    expect(
      await screen.findByText('Cleaned up 7 expired cache entries'),
    ).toBeTruthy()
  })

  it('starts bulk import, disables the button while running, and polls progress', async () => {
    installRoutes([
      { job_id: null, state: 'idle', running: false, phase: 'idle', total: 0, cached: 0, skipped: 0, failed: 0, started_at: null, finished_at: null, last_error: null },
      { job_id: 'job-1', state: 'running', running: true, phase: 'importing', total: 4, cached: 2, skipped: 1, failed: 1, started_at: '2026-01-01T00:00:00Z', finished_at: null, last_error: 'detail failed' },
      { job_id: 'job-1', state: 'completed', running: false, phase: 'complete', total: 4, cached: 3, skipped: 1, failed: 0, started_at: '2026-01-01T00:00:00Z', finished_at: '2026-01-01T00:01:00Z', last_error: null },
    ])
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    expect(await screen.findByText('Bulk Metadata Import')).toBeTruthy()
    const startButton = screen.getByRole('button', { name: /Start Bulk Import/ })
    fireEvent.click(startButton)

    expect(await screen.findByText('Running')).toBeTruthy()
    await waitFor(() => expect(startButton.disabled).toBe(true))
    expect(
      global.fetch.mock.calls.some(
        ([input, init]) => pathOf(input) === '/api/v1/import/start' && init?.method === 'POST',
      ),
    ).toBe(true)

    expect(await screen.findByText(/Total: 4 · Processed: 0 · Cached: 2 · Skipped: 1 · Failed: 1/, {}, { timeout: 4000 })).toBeTruthy()
    expect(await screen.findByText(/Last error: detail failed/, {}, { timeout: 4000 })).toBeTruthy()
    expect(await screen.findByText('completed', {}, { timeout: 6000 })).toBeTruthy()
    await waitFor(() => expect(startButton.disabled).toBe(false))
  })

  it('exposes key generation, rotation, and revocation without leaking the new key', async () => {
    installRoutes()
    const onApiKeyCleared = vi.fn()
    render(<SettingsPage onApiKeyCleared={onApiKeyCleared} />)

    expect(await screen.findByText('Active')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Generate New Key/ }))
    expect(await screen.findByText('new-generated-key')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Rotate/ }))
    expect(await screen.findByText('new-rotated-key')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Revoke/ }))
    await waitFor(() => expect(onApiKeyCleared).toHaveBeenCalledTimes(1))
  })

  it('displays cache stats and purges all cached entries', async () => {
    installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    expect(await screen.findByText('Metadata entries')).toBeTruthy()
    expect(await screen.findByText('75%')).toBeTruthy()
    expect(await screen.findByText('2.0 KB')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Purge Cache' }))

    expect(window.confirm).toHaveBeenCalledWith(
      'Purge all cached metadata, images, and searches?',
    )
    expect(await screen.findByText('Purged 18 cached entries')).toBeTruthy()
  })

  it('tests the TMDB provider connection', async () => {
    installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Test Connection' }))

    expect(await screen.findByText('TMDB connection successful')).toBeTruthy()
    expect(
      global.fetch.mock.calls.some(
        ([input, init]) =>
          pathOf(input) === '/api/v1/settings/providers/tmdb/test' &&
          init?.method === 'POST',
      ),
    ).toBe(true)
  })
})
