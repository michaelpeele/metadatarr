import React, { useState, useEffect } from 'react'
import { Key, Database, Trash2, RotateCw, AlertCircle, CheckCircle, Settings as SettingsIcon } from 'lucide-react'
import PlexSettings from '../components/PlexSettings'
import {
  getSettings,
  updateSettings,
  cleanupCache,
  getKeyStatus,
  rotateApiKey,
  revokeApiKey,
  createApiKey,
  setApiKey as saveApiKey,
  clearApiKey,
  startBulkImport,
  getBulkImportStatus
} from '../api'

const PROVIDER_OPTIONS = [
  { value: 'tmdb', label: 'TMDB' },
  { value: 'tvdb', label: 'TVDB' },
  { value: 'omdb', label: 'OMDb' },
  { value: 'anilist', label: 'AniList' }
]

function SettingsPage({ onApiKeyCleared }) {
  const [settings, setSettings] = useState(null)
  const [keyStatus, setKeyStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [cleaningCache, setCleaningCache] = useState(false)
  const [generatingKey, setGeneratingKey] = useState(false)
  const [newKey, setNewKey] = useState(null)
  const [message, setMessage] = useState(null)
  const [bulkImport, setBulkImport] = useState(null)
  const [bulkStarting, setBulkStarting] = useState(false)

  useEffect(() => {
    loadSettings()
    loadKeyStatus()
    refreshBulkImportStatus()
  }, [])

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

  const handleSaveSettings = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      // The GET response masks tmdb_api_key; never send the mask back as a secret.
      const payload = { ...settings }
      if (typeof payload.tmdb_api_key === 'string' && payload.tmdb_api_key.includes('*')) {
        delete payload.tmdb_api_key
      }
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

  const handleCleanupCache = async () => {
    if (!confirm('Clean up expired cache entries?')) return

    setCleaningCache(true)
    try {
      const result = await cleanupCache()
      setMessage({
        type: 'success',
        text: `Cleaned up ${result.deleted_count} expired cache entries`
      })
      setTimeout(() => setMessage(null), 5000)
    } catch (err) {
      console.error('Failed to cleanup cache:', err)
      setMessage({ type: 'error', text: 'Failed to cleanup cache' })
    } finally {
      setCleaningCache(false)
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

          {keyStatus?.active ? (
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

          {newKey && (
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
                Total: {bulkImport.total} · Cached: {bulkImport.cached} · Skipped: {bulkImport.skipped} · Failed: {bulkImport.failed}
              </p>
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
            Remove expired TMDB metadata and image cache entries to free up storage space.
          </p>

          <button
            onClick={handleCleanupCache}
            disabled={cleaningCache}
            className="flex items-center gap-2 px-4 py-2 bg-slate-900 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700 transition-colors disabled:opacity-50"
          >
            <Trash2 className={`w-4 h-4 ${cleaningCache ? 'animate-spin' : ''}`} />
            {cleaningCache ? 'Cleaning...' : 'Cleanup Cache'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default SettingsPage
