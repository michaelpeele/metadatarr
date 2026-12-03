import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import SettingsPage from '../src/pages/SettingsPage'

const pathOf = (input) => new URL(String(input), 'http://localhost').pathname

const baseSettings = {
  tmdb_api_key: null,
  cache_ttl_days: 30,
  image_cache_enabled: true,
  enabled_providers: ['tmdb', 'tvdb', 'omdb', 'anilist'],
  webhooks_enabled: false,
  webhook_timeout_seconds: 5,
  webhook_max_attempts: 3,
  webhook_retry_backoff_seconds: 2,
  webhook_allow_private_targets: false,
}

const installRoutes = (initialWebhooks = []) => {
  let webhooks = [...initialWebhooks]
  const calls = []

  global.fetch.mockImplementation(async (input, init = {}) => {
    const pathname = pathOf(input)
    const method = init.method || 'GET'
    const body = init.body ? JSON.parse(init.body) : null
    calls.push({ pathname, method, body })

    if (pathname === '/api/v1/settings' && method === 'GET') {
      return globalThis.jsonResponse(baseSettings)
    }
    if (pathname === '/api/v1/settings' && method === 'PATCH') {
      return globalThis.jsonResponse({ ...baseSettings, ...body })
    }
    if (pathname === '/api/v1/auth/keys/status') {
      return globalThis.jsonResponse({ active: true, prefix: 'abcdefgh12345678' })
    }
    if (pathname === '/api/v1/import/status') {
      return globalThis.jsonResponse({
        job_id: null, state: 'idle', running: false, phase: 'idle',
        total: 0, cached: 0, skipped: 0, failed: 0,
        started_at: null, finished_at: null, last_error: null,
      })
    }
    if (pathname === '/api/v1/webhooks' && method === 'GET') {
      return globalThis.jsonResponse(webhooks)
    }
    if (pathname === '/api/v1/webhooks' && method === 'POST') {
      const created = {
        id: 7,
        url: body.url,
        description: body.description,
        signing_secret: 'new-****-secret',
        is_active: body.is_active,
      }
      webhooks = [...webhooks, created]
      return globalThis.jsonResponse(created, 201)
    }

    const match = pathname.match(/^\/api\/v1\/webhooks\/(\d+)(\/test)?$/)
    if (match) {
      const id = Number(match[1])
      if (match[2] && method === 'POST') {
        return globalThis.jsonResponse({ delivery_id: 'delivery-uuid-1', status: 'success' })
      }
      if (method === 'DELETE') {
        webhooks = webhooks.filter((webhook) => webhook.id !== id)
        return globalThis.jsonResponse(null, 204)
      }
    }

    return globalThis.jsonResponse({})
  })

  return { calls }
}

const existingWebhook = {
  id: 1,
  url: 'https://example.com/hooks/metadatarr',
  description: 'Existing consumer',
  signing_secret: 'abcd********wxyz',
  is_active: true,
}

describe('webhook settings card', () => {
  it('renders subscriptions with a masked secret', async () => {
    installRoutes([existingWebhook])
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    expect(await screen.findByText('Webhook Notifications')).toBeTruthy()
    expect(await screen.findByText(existingWebhook.url)).toBeTruthy()
    expect(screen.getByText('Existing consumer')).toBeTruthy()
    expect(screen.getByText('abcd********wxyz')).toBeTruthy()
    expect(screen.queryByText('plaintext-secret')).toBeNull()
  })

  it('creates a subscription from the add form', async () => {
    const { calls } = installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    expect(await screen.findByText('No webhook subscriptions yet.')).toBeTruthy()

    fireEvent.change(screen.getByLabelText('Webhook URL'), {
      target: { value: 'https://hooks.example.com/metadatarr' },
    })
    fireEvent.change(screen.getByLabelText('Webhook Description'), {
      target: { value: 'New consumer' },
    })
    fireEvent.change(screen.getByLabelText('Signing Secret'), {
      target: { value: 'plaintext-secret' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add Webhook' }))

    await waitFor(() => {
      const create = calls.find(
        (call) => call.pathname === '/api/v1/webhooks' && call.method === 'POST',
      )
      expect(create).toBeTruthy()
      expect(create.body).toEqual({
        url: 'https://hooks.example.com/metadatarr',
        description: 'New consumer',
        is_active: true,
        signing_secret: 'plaintext-secret',
      })
    })

    expect(await screen.findByText('https://hooks.example.com/metadatarr')).toBeTruthy()
    expect(await screen.findByText('new-****-secret')).toBeTruthy()
  })

  it('sends a test delivery and shows the status', async () => {
    const { calls } = installRoutes([existingWebhook])
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Test webhook 1' }))

    expect(
      await screen.findByText('Webhook test delivery success (delivery-uuid-1)'),
    ).toBeTruthy()
    expect(
      calls.some(
        (call) =>
          call.pathname === '/api/v1/webhooks/1/test' && call.method === 'POST',
      ),
    ).toBe(true)
  })

  it('deletes a subscription', async () => {
    const { calls } = installRoutes([existingWebhook])
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Delete webhook 1' }))

    expect(window.confirm).toHaveBeenCalledWith('Delete this webhook subscription?')
    expect(await screen.findByText('No webhook subscriptions yet.')).toBeTruthy()
    expect(
      calls.some(
        (call) =>
          call.pathname === '/api/v1/webhooks/1' && call.method === 'DELETE',
      ),
    ).toBe(true)
  })

  it('saves webhook settings with a separate payload', async () => {
    const { calls } = installRoutes()
    render(<SettingsPage onApiKeyCleared={vi.fn()} />)

    const enable = await screen.findByLabelText('Enable webhook notifications')
    fireEvent.click(enable)
    fireEvent.change(screen.getByLabelText('Webhook Timeout (seconds)'), {
      target: { value: '9' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save Webhook Settings' }))

    await waitFor(() => {
      const patch = calls.find(
        (call) =>
          call.pathname === '/api/v1/settings' && call.method === 'PATCH',
      )
      expect(patch).toBeTruthy()
      expect(patch.body).toEqual({
        webhooks_enabled: true,
        webhook_timeout_seconds: 9,
        webhook_max_attempts: 3,
        webhook_retry_backoff_seconds: 2,
        webhook_allow_private_targets: false,
      })
    })

    expect(await screen.findByText('Webhook settings saved successfully')).toBeTruthy()
  })
})
