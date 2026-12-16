import React, { useState, useEffect } from 'react'
import { Key, Database, Trash2, RotateCw, AlertCircle, CheckCircle, Settings as SettingsIcon, Webhook, Send, Plus } from 'lucide-react'
import PlexSettings from '../components/PlexSettings'
import {
  getSettings,
  updateSettings,
  cleanupCache,
  getCacheStats,
  purgeCache,
  testProviderConnection,
  getKeyStatus,
  rotateApiKey,
  revokeApiKey,
  createApiKey,
  setApiKey as saveApiKey,
  clearApiKey,
  startBulkImport,
  getBulkImportStatus,
  listWebhooks,
  createWebhook,
  deleteWebhook,
  testWebhook
} from '../api'

const formatBytes = (bytes) => {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

const PROVIDER_OPTIONS = [
  { value: 'tmdb', label: 'TMDB' },
  { value: 'tvdb', label: 'TVDB' },
  { value: 'omdb', label: 'OMDb' },
  { value: 'anilist', label: 'AniList' }
]

function SettingsPage({ onApiKeyCleared, authDisabled = false }) {
  const [settings, setSettings] = useState(null)
  const [keyStatus, setKeyStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [cleaningCache, setCleaningCache] = useState(false)
  const [cacheStats, setCacheStats] = useState(null)
  const [purgingCache, setPurgingCache] = useState(false)
  const [testingProvider, setTestingProvider] = useState(null)
  const [generatingKey, setGeneratingKey] = useState(false)
  const [newKey, setNewKey] = useState(null)
  const [message, setMessage] = useState(null)
  const [bulkImport, setBulkImport] = useState(null)
  const [bulkStarting, setBulkStarting] = useState(false)
  const [webhooks, setWebhooks] = useState([])
  const [webhookForm, setWebhookForm] = useState({
    url: '',
    description: '',
    signing_secret: '',
    is_active: true,
  })
  const [webhookSaving, setWebhookSaving] = useState(false)
  const [webhookSettingsSaving, setWebhookSettingsSaving] = useState(false)
  const [testingWebhook, setTestingWebhook] = useState(null)
  const [deletingWebhook, setDeletingWebhook] = useState(null)

  useEffect(() => {
    loadSettings()
    if (!authDisabled) {
      loadKeyStatus()
    }
    refreshBulkImportStatus()
    loadWebhooks()
    loadCacheStats()
  }, [authDisabled])

  useEffect(() => {
    if (!bulkImport?.running) return undefined
    const timer = setInterval(refreshBulkImportStatus, 2000)
    return () => clearInterval(timer)
  }, [bulkImport?.running])

  const loadSettings = async () => {
    try {
      const data = await getSettings()
      setSettings(data)
    } catch (err) {
      console.error('Failed to load settings:', err)
    } finally {
      setLoading(false)
    }
  }

  const loadKeyStatus = async () => {
    try {
      const data = await getKeyStatus()
      setKeyStatus(data)
    } catch (err) {
      console.error('Failed to load key status:', err)
    }
  }

  const refreshBulkImportStatus = async () => {
    try {
      setBulkImport(await getBulkImportStatus())
    } catch (err) {
      console.error('Failed to load bulk import status:', err)
    }
  }

  const handleStartBulkImport = async () => {
    setBulkStarting(true)
    try {
      const result = await startBulkImport()
      setBulkImport(result)
      setMessage({ type: 'success', text: 'Bulk metadata import started' })
    } catch (err) {
      console.error('Failed to start bulk import:', err)
      setMessage({ type: 'error', text: err.message || 'Failed to start bulk import' })
      refreshBulkImportStatus()
    } finally {
      setBulkStarting(false)
    }
  }

  const loadCacheStats = async () => {
    try {
      setCacheStats(await getCacheStats())
    } catch (err) {
      console.error('Failed to load cache stats:', err)
    }
  }

  const loadWebhooks = async () => {
    try {
      const data = await listWebhooks()
      setWebhooks(Array.isArray(data) ? data : [])
    } catch (err) {
      console.error('Failed to load webhooks:', err)
    }
  }

  const handleSaveSettings = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      // The GET response masks tmdb_api_key; never send the mask back as a secret.
      const payload = { ...settings }
      if (typeof payload.tmdb_api_key === 'string' && payload.tmdb_api_key.includes('*')) {
        delete payload.tmdb_api_key
      }
      // Webhook settings have their own save action and payload.
      Object.keys(payload).forEach((key) => {
        if (key.startsWith('webhook')) delete payload[key]
      })
      await updateSettings(payload)
      setMessage({ type: 'success', text: 'Settings saved successfully' })
      setTimeout(() => setMessage(null), 3000)
    } catch (err) {
      console.error('Failed to save settings:', err)
      setMessage({ type: 'error', text: err.message || 'Failed to save settings' })
    } finally {
      setSaving(false)
    }
  }

  const handleSaveWebhookSettings = async () => {
    setWebhookSettingsSaving(true)
    try {
      const payload = {
        webhooks_enabled: Boolean(settings?.webhooks_enabled),
        webhook_timeout_seconds: parseInt(settings?.webhook_timeout_seconds ?? 5, 10),
        webhook_max_attempts: parseInt(settings?.webhook_max_attempts ?? 3, 10),
        webhook_retry_backoff_seconds: parseInt(settings?.webhook_retry_backoff_seconds ?? 2, 10),
        webhook_allow_private_targets: Boolean(settings?.webhook_allow_private_targets),
      }
      const updated = await updateSettings(payload)
      setSettings((current) => ({ ...current, ...payload, ...(updated || {}) }))
      setMessage({ type: 'success', text: 'Webhook settings saved successfully' })
      setTimeout(() => setMessage(null), 3000)
    } catch (err) {
      console.error('Failed to save webhook settings:', err)
      setMessage({ type: 'error', text: err.message || 'Failed to save webhook settings' })
    } finally {
      setWebhookSettingsSaving(false)
    }
  }

  const handleCreateWebhook = async (e) => {
    e.preventDefault()
    if (!webhookForm.url.trim()) {
      setMessage({ type: 'error', text: 'Webhook URL is required' })
      return
    }

    setWebhookSaving(true)
    try {
      const payload = {
        url: webhookForm.url.trim(),
        description: webhookForm.description.trim() || null,
        is_active: webhookForm.is_active,
      }
      if (webhookForm.signing_secret.trim()) {
        payload.signing_secret = webhookForm.signing_secret.trim()
      }
      const created = await createWebhook(payload)
      setWebhooks((current) => [...current, created])
      setWebhookForm({ url: '', description: '', signing_secret: '', is_active: true })
      setMessage({ type: 'success', text: 'Webhook added successfully' })
    } catch (err) {
      console.error('Failed to create webhook:', err)
      setMessage({ type: 'error', text: err.message || 'Failed to create webhook' })
    } finally {
      setWebhookSaving(false)
    }
  }

  const handleTestWebhook = async (webhookId) => {
    setTestingWebhook(webhookId)
    try {
      const result = await testWebhook(webhookId)
      setMessage({
        type: result.status === 'success' ? 'success' : 'error',
        text: `Webhook test delivery ${result.status} (${result.delivery_id})`,
      })
    } catch (err) {
      console.error('Failed to test webhook:', err)
      setMessage({ type: 'error', text: err.message || 'Failed to test webhook' })
    } finally {
      setTestingWebhook(null)
    }
  }

  const handleDeleteWebhook = async (webhookId) => {
    if (!confirm('Delete this webhook subscription?')) return
    setDeletingWebhook(webhookId)
    try {
      await deleteWebhook(webhookId)
      setWebhooks((current) => current.filter((webhook) => webhook.id !== webhookId))
      setMessage({ type: 'success', text: 'Webhook deleted' })
    } catch (err) {
      console.error('Failed to delete webhook:', err)
      setMessage({ type: 'error', text: err.message || 'Failed to delete webhook' })
    } finally {
      setDeletingWebhook(null)
    }
  }

  const handleCleanupCache = async () => {
    if (!confirm('Clean up expired cache entries?')) return

    setCleaningCache(true)
    try {
      const result = await cleanupCache()
      setMessage({
        type: 'success',
        text: `Cleaned up ${result.deleted_count} expired cache entries`
      })
      await loadCacheStats()
      setTimeout(() => setMessage(null), 5000)
    } catch (err) {
      console.error('Failed to cleanup cache:', err)
      setMessage({ type: 'error', text: 'Failed to cleanup cache' })
    } finally {
      setCleaningCache(false)
    }
  }

  const handlePurgeCache = async () => {
    if (!confirm('Purge all cached metadata, images, and searches?')) return

    setPurgingCache(true)
    try {
      const result = await purgeCache()
      setMessage({ type: 'success', text: `Purged ${result.deleted_count} cached entries` })
      await loadCacheStats()
      setTimeout(() => setMessage(null), 5000)
    } catch (err) {
      console.error('Failed to purge cache:', err)
      setMessage({ type: 'error', text: err.message || 'Failed to purge cache' })
    } finally {
      setPurgingCache(false)
    }
  }

  const handleTestProviderConnection = async (provider) => {
    setTestingProvider(provider)
    try {
      await testProviderConnection(provider)
      setMessage({
        type: 'success',
        text: `${provider.toUpperCase()} connection successful`,
      })
    } catch (err) {
      console.error(`Failed to test ${provider}:`, err)
      setMessage({
        type: 'error',
        text: err.message || `${provider.toUpperCase()} connection failed`,
      })
    } finally {
      setTestingProvider(null)
    }
  }

  const handleGenerateKey = async () => {
    if (!confirm('Generate a new MetaDatarr API key? The current key will be revoked immediately.')) return

    setGeneratingKey(true)
    setNewKey(null)
    try {
      const result = await createApiKey()
      setNewKey(result.key)
      saveApiKey(result.key)
      await loadKeyStatus()
      setMessage({ 
        type: 'success', 
        text: 'New MetaDatarr API key generated. Save it now — it will not be shown again!' 
      })
    } catch (err) {
      console.error('Failed to generate key:', err)
      setMessage({ type: 'error', text: 'Failed to generate API key' })
    } finally {
      setGeneratingKey(false)
    }
  }

  const handleRotateKey = async () => {
    if (!confirm('Rotate MetaDatarr API key? Your current key will be revoked and you\'ll need to update it in the UI.')) return

    try {
      const result = await rotateApiKey()
      saveApiKey(result.key)
      setNewKey(result.key)
      await loadKeyStatus()
      setMessage({ type: 'success', text: 'MetaDatarr API key rotated successfully. Save the new key!' })
    } catch (err) {
      console.error('Failed to rotate key:', err)
      setMessage({ type: 'error', text: 'Failed to rotate API key' })
    }
  }

  const handleRevokeKey = async () => {
    if (!confirm('Revoke MetaDatarr API key? You will be logged out and need to enter a new key.')) return

    try {
      await revokeApiKey()
      clearApiKey()
      onApiKeyCleared()
    } catch (err) {
      console.error('Failed to revoke key:', err)
      setMessage({ type: 'error', text: 'Failed to revoke API key' })
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-emerald-400"></div>
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-2xl font-bold text-slate-100">Settings</h2>
      </div>

      {message && (
        <div className={`mb-6 p-4 rounded-lg border flex items-center gap-2 ${
          message.type === 'success' 
            ? 'bg-emerald-500/10 border-emerald-500 text-emerald-400'
            : 'bg-red-500/10 border-red-500 text-red-400'
        }`}>
          {message.type === 'success' ? (
            <CheckCircle className="w-5 h-5" />
          ) : (
            <AlertCircle className="w-5 h-5" />
          )}
          {message.text}
        </div>
      )}

      <div className="space-y-6">
        {/* API Key Management */}
        <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
          <div className="flex items-center gap-2 mb-4">
            <Key className="w-5 h-5 text-emerald-400" />
            <h3 className="text-lg font-semibold text-slate-100">MetaDatarr API Key</h3>
          </div>

          <p className="text-slate-400 text-sm mb-4">
            The API key authenticates access to this MetaDatarr instance. Use it in your API requests via the{' '}
            <code className="bg-slate-900 px-1.5 py-0.5 rounded text-emerald-400 text-xs">Authorization: Bearer &lt;key&gt;</code>{' '}
            header.
          </p>

          {authDisabled ? (
            <p className="text-slate-400 text-sm">
              API-key authentication is disabled for this instance. Keep this mode for local development only.
            </p>
          ) : keyStatus?.active ? (
            <div className="space-y-4">
              <div className="p-4 bg-slate-900 rounded-lg">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-slate-400 text-sm">Current Key</span>
                  <span className="px-2 py-1 bg-emerald-500/20 text-emerald-400 text-xs rounded font-mono">
                    Active
                  </span>
                </div>
                <p className="text-slate-300 font-mono text-sm">{keyStatus.prefix}...</p>
                {keyStatus.created_at && (
                  <p className="text-slate-500 text-xs mt-2">
                    Created: {new Date(keyStatus.created_at).toLocaleString()}
                  </p>
                )}
                {keyStatus.last_used_at && (
                  <p className="text-slate-500 text-xs mt-1">
                    Last used: {new Date(keyStatus.last_used_at).toLocaleString()}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  onClick={handleGenerateKey}
                  disabled={generatingKey}
                  className="flex items-center gap-2 px-4 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
                >
                  <Key className={`w-4 h-4 ${generatingKey ? 'animate-spin' : ''}`} />
                  {generatingKey ? 'Generating...' : 'Generate New Key'}
                </button>
                <button
                  onClick={handleRotateKey}
                  className="flex items-center gap-2 px-4 py-2 bg-slate-900 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700 transition-colors"
                >
                  <RotateCw className="w-4 h-4" />
                  Rotate
                </button>
                <button
                  onClick={handleRevokeKey}
                  className="flex items-center gap-2 px-4 py-2 bg-red-500/10 hover:bg-red-500/20 text-red-400 rounded-lg border border-red-500/50 transition-colors"
                >
                  <Trash2 className="w-4 h-4" />
                  Revoke
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <p className="text-slate-400">No active MetaDatarr API key.</p>
              <button
                onClick={handleGenerateKey}
                disabled={generatingKey}
                className="flex items-center gap-2 px-4 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
              >
                <Key className={`w-4 h-4 ${generatingKey ? 'animate-spin' : ''}`} />
                {generatingKey ? 'Generating...' : 'Generate API Key'}
              </button>
            </div>
          )}

          {!authDisabled && newKey && (
            <div className="mt-4 p-4 bg-emerald-900/30 border border-emerald-500/50 rounded-lg">
              <p className="text-emerald-300 text-sm font-medium mb-2">
                ⚠️ Save this MetaDatarr API key now — it will not be shown again:
              </p>
              <div className="flex items-center gap-2">
                <code className="flex-1 bg-slate-900 px-3 py-2 rounded text-emerald-400 text-sm font-mono break-all">
                  {newKey}
                </code>
                <button
                  onClick={() => {
                    navigator.clipboard.writeText(newKey)
                    setMessage({ type: 'success', text: 'Key copied to clipboard' })
                    setTimeout(() => setMessage(null), 2000)
                  }}
                  className="px-3 py-2 bg-slate-700 hover:bg-slate-600 text-slate-300 rounded text-sm whitespace-nowrap"
                >
                  Copy
                </button>
              </div>
            </div>
          )}
        </div>

        {/* TMDB Settings */}
        {settings && (
          <form onSubmit={handleSaveSettings}>
            <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
              <div className="flex items-center gap-2 mb-4">
                <Database className="w-5 h-5 text-emerald-400" />
                <h3 className="text-lg font-semibold text-slate-100">TMDB Configuration</h3>
              </div>

              <p className="text-slate-400 text-sm mb-4">
                Connect your TMDB (The Movie Database) API key to enable metadata lookups, poster fetching, and media search.
              </p>

              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">
                    TMDB API Key
                  </label>
                  <input
                    type="password"
                    value={settings.tmdb_api_key || ''}
                    onChange={(e) => setSettings({ ...settings, tmdb_api_key: e.target.value })}
                    placeholder="Enter your TMDB API key (v3 auth)"
                    className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                  />
                  <p className="text-slate-500 text-xs mt-1">
                    Get your free API key from{' '}
                    <a
                      href="https://www.themoviedb.org/settings/api"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-emerald-400 hover:underline"
                    >
                      themoviedb.org/settings/api
                    </a>
                  </p>
                  <button
                    type="button"
                    onClick={() => handleTestProviderConnection('tmdb')}
                    disabled={testingProvider === 'tmdb'}
                    className="mt-2 flex items-center gap-2 px-4 py-2 bg-slate-900 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700 transition-colors disabled:opacity-50"
                  >
                    <CheckCircle className="w-4 h-4" />
                    {testingProvider === 'tmdb' ? 'Testing...' : 'Test Connection'}
                  </button>
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">
                    Cache TTL (days)
                  </label>
                  <input
                    type="number"
                    value={settings.cache_ttl_days || 30}
                    onChange={(e) => setSettings({ ...settings, cache_ttl_days: parseInt(e.target.value) })}
                    min="1"
                    max="365"
                    className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-emerald-500"
                  />
                  <p className="text-slate-500 text-xs mt-1">
                    How long to cache TMDB metadata before refreshing (default: 30 days)
                  </p>
                </div>

                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">
                    Enabled Search Providers
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    {PROVIDER_OPTIONS.map((option) => {
                      const enabled = (settings.enabled_providers || []).includes(option.value)
                      return (
                        <label
                          key={option.value}
                          htmlFor={`enabled-provider-${option.value}`}
                          className="flex items-center gap-2 text-slate-300"
                        >
                          <input
                            id={`enabled-provider-${option.value}`}
                            type="checkbox"
                            checked={enabled}
                            onChange={(e) => {
                              const current = settings.enabled_providers || []
                              const next = e.target.checked
                                ? [...current, option.value]
                                : current.filter((provider) => provider !== option.value)
                              setSettings({ ...settings, enabled_providers: next })
                            }}
                            className="w-4 h-4 text-emerald-500 bg-slate-900 border-slate-700 rounded"
                          />
                          {option.label}
                        </label>
                      )
                    })}
                  </div>
                  <p className="text-slate-500 text-xs mt-1">
                    Providers included when searching with All providers.
                  </p>
                </div>

                <button
                  type="submit"
                  disabled={saving}
                  className="px-6 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
                >
                  {saving ? 'Saving...' : 'Save Settings'}
                </button>
              </div>
            </div>
          </form>
        )}

        {/* Plex Linking */}
        <PlexSettings />

        {/* Bulk Metadata Import */}
        <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
          <div className="flex items-center gap-2 mb-4">
            <Database className="w-5 h-5 text-emerald-400" />
            <h3 className="text-lg font-semibold text-slate-100">Bulk Metadata Import</h3>
          </div>

          <p className="text-slate-400 text-sm mb-4">
            Pre-cache metadata and images for every item in all registered sources. The import runs in the background.
          </p>

          <button
            onClick={handleStartBulkImport}
            disabled={bulkStarting || Boolean(bulkImport?.running)}
            className="flex items-center gap-2 px-4 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
          >
            <Database className={`w-4 h-4 ${bulkImport?.running ? 'animate-spin' : ''}`} />
            {bulkStarting ? 'Starting...' : 'Start Bulk Import'}
          </button>

          {bulkImport && (
            <div className="mt-4 p-4 bg-slate-900 rounded-lg" aria-live="polite">
              <p className="text-slate-300 text-sm">
                Status: <span className="text-emerald-400">{bulkImport.running ? 'Running' : (bulkImport.state || 'Idle')}</span>
                {bulkImport.phase && <span className="text-slate-400"> · {bulkImport.phase}</span>}
              </p>
              <p className="text-slate-400 text-xs mt-2">
                Total: {bulkImport.total} · Processed: {bulkImport.processed ?? 0} · Cached: {bulkImport.cached} · Skipped: {bulkImport.skipped} · Failed: {bulkImport.failed}
              </p>
              {bulkImport.current_item && bulkImport.running && (
                <p className="text-slate-400 text-xs mt-1 truncate">Loading: {bulkImport.current_item}</p>
              )}
              {bulkImport.running && bulkImport.total > 0 && (
                <div className="mt-2 h-1.5 bg-slate-800 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-emerald-400 transition-all duration-500"
                    style={{
                      width: `${Math.min(100, Math.round(((bulkImport.processed || 0) / bulkImport.total) * 100))}%`,
                    }}
                  />
                </div>
              )}
              {bulkImport.last_error && (
                <p className="text-red-400 text-xs mt-2">Last error: {bulkImport.last_error}</p>
              )}
            </div>
          )}
        </div>

        {/* Cache Management */}
        <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
          <div className="flex items-center gap-2 mb-4">
            <SettingsIcon className="w-5 h-5 text-emerald-400" />
            <h3 className="text-lg font-semibold text-slate-100">Cache Management</h3>
          </div>

          <p className="text-slate-400 text-sm mb-4">
            Inspect cached entries, remove expired rows, or purge every cached metadata, image, and search entry.
          </p>

          {cacheStats && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">Metadata entries</p>
                <p className="text-slate-100 text-lg font-semibold">{cacheStats.metadata_entries}</p>
              </div>
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">Image entries</p>
                <p className="text-slate-100 text-lg font-semibold">{cacheStats.image_entries}</p>
              </div>
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">Search entries</p>
                <p className="text-slate-100 text-lg font-semibold">{cacheStats.search_entries}</p>
              </div>
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">Expired entries</p>
                <p className="text-slate-100 text-lg font-semibold">{cacheStats.expired_entries}</p>
              </div>
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">Cache hits</p>
                <p className="text-slate-100 text-lg font-semibold">{cacheStats.hits}</p>
              </div>
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">Cache misses</p>
                <p className="text-slate-100 text-lg font-semibold">{cacheStats.misses}</p>
              </div>
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">Hit rate</p>
                <p className="text-slate-100 text-lg font-semibold">{Math.round((cacheStats.hit_rate || 0) * 100)}%</p>
              </div>
              <div className="p-3 bg-slate-900 rounded-lg">
                <p className="text-slate-500 text-xs">DB size</p>
                <p className="text-slate-100 text-lg font-semibold">{formatBytes(cacheStats.db_size_bytes)}</p>
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              onClick={handleCleanupCache}
              disabled={cleaningCache}
              className="flex items-center gap-2 px-4 py-2 bg-slate-900 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700 transition-colors disabled:opacity-50"
            >
              <Trash2 className={`w-4 h-4 ${cleaningCache ? 'animate-spin' : ''}`} />
              {cleaningCache ? 'Cleaning...' : 'Cleanup Cache'}
            </button>
            <button
              onClick={handlePurgeCache}
              disabled={purgingCache}
              className="flex items-center gap-2 px-4 py-2 bg-red-500/10 hover:bg-red-500/20 text-red-400 rounded-lg border border-red-500/50 transition-colors disabled:opacity-50"
            >
              <Trash2 className={`w-4 h-4 ${purgingCache ? 'animate-spin' : ''}`} />
              {purgingCache ? 'Purging...' : 'Purge Cache'}
            </button>
          </div>
        </div>

        {/* Webhook Notifications */}
        <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
          <div className="flex items-center gap-2 mb-4">
            <Webhook className="w-5 h-5 text-emerald-400" />
            <h3 className="text-lg font-semibold text-slate-100">Webhook Notifications</h3>
          </div>

          <p className="text-slate-400 text-sm mb-4">
            Notify consumers when MetaDatarr writes or refreshes a metadata cache entry.
            Webhooks are disabled by default; deliveries run in the background.
          </p>

          <div className="space-y-4">
            <label className="flex items-center gap-2 text-slate-300">
              <input
                type="checkbox"
                checked={Boolean(settings?.webhooks_enabled)}
                onChange={(e) => setSettings((current) => ({ ...(current || {}), webhooks_enabled: e.target.checked }))}
                className="w-4 h-4 text-emerald-500 bg-slate-900 border-slate-700 rounded"
              />
              Enable webhook notifications
            </label>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label htmlFor="webhook-timeout" className="block text-sm font-medium text-slate-300 mb-2">
                  Webhook Timeout (seconds)
                </label>
                <input
                  id="webhook-timeout"
                  type="number"
                  min="1"
                  max="30"
                  value={settings?.webhook_timeout_seconds ?? 5}
                  onChange={(e) => setSettings((current) => ({ ...(current || {}), webhook_timeout_seconds: parseInt(e.target.value, 10) }))}
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label htmlFor="webhook-max-attempts" className="block text-sm font-medium text-slate-300 mb-2">
                  Webhook Max Attempts
                </label>
                <input
                  id="webhook-max-attempts"
                  type="number"
                  min="1"
                  max="10"
                  value={settings?.webhook_max_attempts ?? 3}
                  onChange={(e) => setSettings((current) => ({ ...(current || {}), webhook_max_attempts: parseInt(e.target.value, 10) }))}
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label htmlFor="webhook-retry-backoff" className="block text-sm font-medium text-slate-300 mb-2">
                  Webhook Retry Backoff (seconds)
                </label>
                <input
                  id="webhook-retry-backoff"
                  type="number"
                  min="0"
                  max="300"
                  value={settings?.webhook_retry_backoff_seconds ?? 2}
                  onChange={(e) => setSettings((current) => ({ ...(current || {}), webhook_retry_backoff_seconds: parseInt(e.target.value, 10) }))}
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-emerald-500"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-slate-300">
              <input
                type="checkbox"
                checked={Boolean(settings?.webhook_allow_private_targets)}
                onChange={(e) => setSettings((current) => ({ ...(current || {}), webhook_allow_private_targets: e.target.checked }))}
                className="w-4 h-4 text-emerald-500 bg-slate-900 border-slate-700 rounded"
              />
              Allow private webhook targets (SSRF opt-in for local receivers)
            </label>

            <button
              type="button"
              onClick={handleSaveWebhookSettings}
              disabled={webhookSettingsSaving}
              className="px-6 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
            >
              {webhookSettingsSaving ? 'Saving...' : 'Save Webhook Settings'}
            </button>
          </div>

          <div className="mt-6 border-t border-slate-700 pt-4">
            <h4 className="text-slate-200 font-medium mb-3">Subscriptions</h4>

            {webhooks.length === 0 ? (
              <p className="text-slate-500 text-sm mb-4">No webhook subscriptions yet.</p>
            ) : (
              <div className="space-y-2 mb-4">
                {webhooks.map((webhook) => (
                  <div
                    key={webhook.id}
                    className="flex flex-col md:flex-row md:items-center md:justify-between gap-3 p-3 bg-slate-900 rounded-lg"
                  >
                    <div className="min-w-0">
                      <p className="text-slate-200 font-mono text-sm break-all">{webhook.url}</p>
                      {webhook.description && (
                        <p className="text-slate-400 text-xs mt-1">{webhook.description}</p>
                      )}
                      <p className="text-slate-500 text-xs mt-1">
                        Secret: <code className="text-emerald-400">{webhook.signing_secret || 'unavailable'}</code>
                        {' · '}
                        <span className={webhook.is_active ? 'text-emerald-400' : 'text-slate-500'}>
                          {webhook.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        aria-label={`Test webhook ${webhook.id}`}
                        onClick={() => handleTestWebhook(webhook.id)}
                        disabled={testingWebhook === webhook.id}
                        className="flex items-center gap-2 px-3 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700 transition-colors disabled:opacity-50"
                      >
                        <Send className="w-4 h-4" />
                        {testingWebhook === webhook.id ? 'Testing...' : 'Test'}
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete webhook ${webhook.id}`}
                        onClick={() => handleDeleteWebhook(webhook.id)}
                        disabled={deletingWebhook === webhook.id}
                        className="flex items-center gap-2 px-3 py-2 bg-red-500/10 hover:bg-red-500/20 text-red-400 rounded-lg border border-red-500/50 transition-colors disabled:opacity-50"
                      >
                        <Trash2 className="w-4 h-4" />
                        {deletingWebhook === webhook.id ? 'Deleting...' : 'Delete'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <form onSubmit={handleCreateWebhook} className="space-y-3">
              <div>
                <label htmlFor="webhook-url" className="block text-sm font-medium text-slate-300 mb-2">
                  Webhook URL
                </label>
                <input
                  id="webhook-url"
                  type="url"
                  value={webhookForm.url}
                  onChange={(e) => setWebhookForm({ ...webhookForm, url: e.target.value })}
                  placeholder="https://example.com/hooks/metadatarr"
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label htmlFor="webhook-description" className="block text-sm font-medium text-slate-300 mb-2">
                  Webhook Description
                </label>
                <input
                  id="webhook-description"
                  type="text"
                  value={webhookForm.description}
                  onChange={(e) => setWebhookForm({ ...webhookForm, description: e.target.value })}
                  placeholder="Optional description"
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label htmlFor="webhook-secret" className="block text-sm font-medium text-slate-300 mb-2">
                  Signing Secret
                </label>
                <input
                  id="webhook-secret"
                  type="password"
                  value={webhookForm.signing_secret}
                  onChange={(e) => setWebhookForm({ ...webhookForm, signing_secret: e.target.value })}
                  placeholder="Optional; generated if omitted"
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <label className="flex items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  checked={webhookForm.is_active}
                  onChange={(e) => setWebhookForm({ ...webhookForm, is_active: e.target.checked })}
                  className="w-4 h-4 text-emerald-500 bg-slate-900 border-slate-700 rounded"
                />
                Active subscription
              </label>
              <button
                type="submit"
                disabled={webhookSaving}
                className="flex items-center gap-2 px-4 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
              >
                <Plus className="w-4 h-4" />
                {webhookSaving ? 'Adding...' : 'Add Webhook'}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}

export default SettingsPage
