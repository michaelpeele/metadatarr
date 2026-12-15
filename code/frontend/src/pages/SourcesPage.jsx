import React, { useState, useEffect, useRef } from 'react'
import {
  Plus,
  FolderOpen,
  Trash2,
  Edit2,
  X,
  Link2,
  ShieldCheck,
  AlertCircle,
  CheckCircle,
  ChevronDown,
  ChevronRight,
} from 'lucide-react'
import FolderTree from '../components/FolderTree'
import {
  listSources,
  createSource,
  updateSource,
  deleteSource,
  getPlexStatus,
  getPlexServers,
  selectPlexServer,
  startPlexOAuth,
  pollPlexOAuth,
} from '../api'

const SOURCE_TYPES = [
  { value: 'plex', label: 'Plex' },
  { value: 'curatarr', label: 'Curatarr' },
  { value: 'splitarr', label: 'Splitarr' },
  { value: 'manual', label: 'Manual / Local filesystem' },
]

const POLL_INTERVAL_MS = 2000
const MAX_POLL_ATTEMPTS = 150
const UNSET_SERVER_VALUE = ''

function SourcesPage() {
  const [sources, setSources] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [showAddModal, setShowAddModal] = useState(false)
  const [editingSource, setEditingSource] = useState(null)
  const [expandedSources, setExpandedSources] = useState([])

  useEffect(() => {
    loadSources()
  }, [])

  const loadSources = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await listSources()
      setSources(data)
    } catch (err) {
      console.error('Failed to load sources:', err)
      setError('Failed to load sources. ' + (err.message || 'Unknown error'))
    } finally {
      setLoading(false)
    }
  }

  const handleDelete = async (id) => {
    if (!confirm('Delete this source? All associated matches will be removed.')) {
      return
    }

    try {
      await deleteSource(id)
      await loadSources()
    } catch (err) {
      console.error('Failed to delete source:', err)
      setError('Failed to delete source. ' + (err.message || 'Unknown error'))
    }
  }

  const toggleSource = (id) => {
    setExpandedSources((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    )
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-emerald-400"></div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="text-center py-12">
        <h2 className="text-xl font-semibold text-red-400 mb-2">Error</h2>
        <p className="text-slate-400 mb-6">{error}</p>
        <button
          onClick={loadSources}
          className="px-6 py-2 bg-emerald-500 hover:bg-emerald-600 text-white rounded-lg font-medium transition-colors"
        >
          Retry
        </button>
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-2xl font-bold text-slate-100">Media Sources</h2>
        <button
          onClick={() => setShowAddModal(true)}
          className="flex items-center gap-2 px-4 py-2 bg-emerald-500 hover:bg-emerald-600 text-white rounded-lg font-medium transition-colors"
        >
          <Plus className="w-4 h-4" />
          Add Source
        </button>
      </div>

      {sources.length === 0 ? (
        <div className="text-center py-12 bg-slate-800 rounded-lg border border-slate-700">
          <FolderOpen className="w-16 h-16 text-slate-600 mx-auto mb-4" />
          <h3 className="text-xl font-semibold text-slate-300 mb-2">No Sources</h3>
          <p className="text-slate-400 mb-6">
            Add a source to start tracking your media files
          </p>
          <button
            onClick={() => setShowAddModal(true)}
            className="px-6 py-2 bg-emerald-500 hover:bg-emerald-600 text-white rounded-lg font-medium transition-colors"
          >
            Add Your First Source
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          {sources.map((source) => {
            const expanded = expandedSources.includes(source.id)
            const Chevron = expanded ? ChevronDown : ChevronRight

            return (
              <div
                key={source.id}
                className="bg-slate-800 rounded-lg border border-slate-700"
              >
                <div className="flex items-start justify-between gap-3 p-4">
                  <button
                    type="button"
                    onClick={() => toggleSource(source.id)}
                    aria-expanded={expanded}
                    className="flex items-start gap-2 flex-1 min-w-0 text-left"
                  >
                    <Chevron className="w-5 h-5 text-slate-500 flex-shrink-0 mt-0.5" />
                    <FolderOpen className="w-5 h-5 text-emerald-400 flex-shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <h3 className="font-semibold text-slate-100">{source.name}</h3>
                        <span className="px-2 py-0.5 bg-slate-900 border border-slate-700 text-slate-400 text-xs rounded capitalize">
                          {source.source_type}
                        </span>
                      </div>
                      {source.base_path && (
                        <p className="text-slate-500 text-sm font-mono break-all mt-1">
                          {source.base_path}
                        </p>
                      )}
                    </div>
                  </button>

                  <div className="flex gap-1 flex-shrink-0">
                    <button
                      onClick={() => setEditingSource(source)}
                      className="p-1 text-slate-400 hover:text-emerald-400 transition-colors"
                      title={`Edit ${source.name}`}
                    >
                      <Edit2 className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handleDelete(source.id)}
                      className="p-1 text-slate-400 hover:text-red-400 transition-colors"
                      title={`Delete ${source.name}`}
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {expanded && (
                  <div className="border-t border-slate-700 p-2">
                    <FolderTree sourceId={source.id} />
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {showAddModal && (
        <SourceModal
          onClose={() => setShowAddModal(false)}
          onSuccess={() => {
            setShowAddModal(false)
            loadSources()
          }}
        />
      )}

      {editingSource && (
        <SourceModal
          source={editingSource}
          onClose={() => setEditingSource(null)}
          onSuccess={() => {
            setEditingSource(null)
            loadSources()
          }}
        />
      )}
    </div>
  )
}

function SourceModal({ source, onClose, onSuccess }) {
  const [formData, setFormData] = useState({
    name: source?.name || '',
    source_type: source?.source_type || 'plex',
    base_path: source?.base_path || '',
  })
  const [submitting, setSubmitting] = useState(false)

  const [plexLinked, setPlexLinked] = useState(false)
  const [plexServers, setPlexServers] = useState([])
  const [plexServer, setPlexServer] = useState(null)
  const [plexLoading, setPlexLoading] = useState(true)
  const [plexError, setPlexError] = useState(null)
  const [linking, setLinking] = useState(false)
  const [authUrl, setAuthUrl] = useState(null)
  const [selecting, setSelecting] = useState(false)

  const mounted = useRef(true)
  const pollingRef = useRef(false)
  const timerRef = useRef(null)

  const clearTimer = () => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
  }

  const wait = (ms) =>
    new Promise((resolve) => {
      timerRef.current = setTimeout(resolve, ms)
    })

  const isPlex = formData.source_type === 'plex'

  const loadPlexState = async () => {
    try {
      const status = await getPlexStatus()
      if (!mounted.current) return
      const linked = status?.linked === true
      setPlexLinked(linked)
      setPlexServer(status?.selected_server ?? null)
      if (linked) {
        const data = await getPlexServers()
        if (!mounted.current) return
        setPlexServers(Array.isArray(data?.servers) ? data.servers : [])
      }
    } catch (err) {
      if (mounted.current) setPlexError(err.message || 'Failed to load Plex link status')
    } finally {
      if (mounted.current) setPlexLoading(false)
    }
  }

  useEffect(() => {
    mounted.current = true
    loadPlexState()

    return () => {
      mounted.current = false
      pollingRef.current = false
      clearTimer()
    }
  }, [])

  const handleServerChange = async (event) => {
    const serverId = event.target.value
    if (!serverId) return

    setPlexError(null)
    setSelecting(true)
    try {
      await selectPlexServer(serverId)
      if (mounted.current) setPlexServer(serverId)
    } catch (err) {
      if (mounted.current) setPlexError(err.message || 'Failed to select Plex server')
    } finally {
      if (mounted.current) setSelecting(false)
    }
  }

  const handleLink = async () => {
    setPlexError(null)
    setAuthUrl(null)
    setLinking(true)
    pollingRef.current = true

    try {
      const { auth_url, pin_id } = await startPlexOAuth()
      if (!mounted.current) return
      setAuthUrl(auth_url)

      const popup = window.open(auth_url, 'plex-auth', 'width=800,height=700')
      if (!popup) {
        setPlexError(
          'Your browser blocked the Plex sign-in window. Use the fallback link below to continue.',
        )
      }

      // Poll for up to ~5 minutes (150 × 2s).
      for (let attempt = 0; attempt < MAX_POLL_ATTEMPTS && pollingRef.current; attempt++) {
        await wait(POLL_INTERVAL_MS)
        if (!pollingRef.current || !mounted.current) return

        const result = await pollPlexOAuth(pin_id)
        if (!mounted.current || !pollingRef.current) return
        if (result.linked !== true) continue

        pollingRef.current = false
        clearTimer()
        setAuthUrl(null)
        setPlexLinked(true)
        const data = await getPlexServers()
        if (!mounted.current) return
        setPlexServers(Array.isArray(data?.servers) ? data.servers : [])
        return
      }

      if (pollingRef.current && mounted.current) {
        setPlexError('Plex authorization timed out. Try linking again.')
      }
    } catch (err) {
      if (mounted.current) setPlexError(err.message || 'Failed to link Plex account')
    } finally {
      pollingRef.current = false
      clearTimer()
      if (mounted.current) setLinking(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()

    if (!formData.name.trim()) {
      alert('Name is required')
      return
    }
    if (!formData.base_path.trim()) {
      alert('Media path is required')
      return
    }

    setSubmitting(true)
    try {
      if (source) {
        await updateSource(source.id, {
          name: formData.name,
          base_path: formData.base_path,
        })
      } else {
        await createSource({
          name: formData.name,
          source_type: formData.source_type,
          base_path: formData.base_path,
        })
      }
      onSuccess()
    } catch (err) {
      console.error('Failed to save source:', err)
      alert(err.message || 'Failed to save source')
    } finally {
      setSubmitting(false)
    }
  }

  const serverValue =
    plexServer && plexServers.some((server) => server.server_id === plexServer)
      ? plexServer
      : UNSET_SERVER_VALUE

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-slate-800 rounded-lg border border-slate-700 w-full max-w-md max-h-full overflow-y-auto">
        <div className="flex items-center justify-between p-4 border-b border-slate-700">
          <h2 className="text-xl font-semibold text-slate-100">
            {source ? 'Edit Source' : 'Add Source'}
          </h2>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-200 transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-4 space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-300 mb-2">
              Name
            </label>
            <input
              type="text"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="My Media Server"
              className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
            />
          </div>

          <div>
            <label
              htmlFor="source-type-select"
              className="block text-sm font-medium text-slate-300 mb-2"
            >
              Source Type
            </label>
            <select
              id="source-type-select"
              value={formData.source_type}
              onChange={(e) => setFormData({ ...formData, source_type: e.target.value })}
              disabled={!!source}
              className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-emerald-500 disabled:opacity-60"
            >
              {SOURCE_TYPES.map((type) => (
                <option key={type.value} value={type.value}>
                  {type.label}
                </option>
              ))}
            </select>
          </div>

          {isPlex && (
            <div className="p-4 bg-slate-900 rounded-lg space-y-3">
              <div className="flex items-center gap-2">
                <Link2 className="w-4 h-4 text-emerald-400" />
                <span className="text-slate-300 text-sm font-medium">Plex account</span>
                {plexLinked ? (
                  <span className="px-2 py-0.5 bg-emerald-500/20 text-emerald-400 text-xs rounded">
                    Linked
                  </span>
                ) : (
                  <span className="text-slate-500 text-xs">Not linked</span>
                )}
              </div>

              {plexError && (
                <div className="p-2 rounded-lg border flex items-center gap-2 bg-red-500/10 border-red-500 text-red-400 text-xs">
                  <AlertCircle className="w-4 h-4 flex-shrink-0" />
                  {plexError}
                </div>
              )}

              {plexLoading ? (
                <p className="text-slate-500 text-sm">Checking Plex link…</p>
              ) : !plexLinked ? (
                <div className="space-y-2">
                  <button
                    type="button"
                    onClick={handleLink}
                    disabled={linking}
                    className="px-4 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white text-sm rounded-lg font-medium transition-colors"
                  >
                    {linking ? 'Waiting for Plex…' : 'Link Plex account'}
                  </button>
                  <p className="text-slate-500 text-xs">
                    Sign in once and MetaDatarr stores the token encrypted on the server. No API
                    URL or token to paste.
                  </p>
                  {authUrl && (
                    <p className="text-slate-500 text-xs">
                      Popup blocked?{' '}
                      <a
                        href={authUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="text-emerald-400 hover:underline"
                      >
                        Open the Plex authorization page
                      </a>
                      .
                    </p>
                  )}
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-emerald-400 text-xs">
                    <CheckCircle className="w-4 h-4" />
                    Plex account linked.
                  </div>
                  <label
                    htmlFor="source-plex-server-select"
                    className="block text-slate-400 text-sm"
                  >
                    Plex server
                  </label>
                  {plexServers.length === 0 ? (
                    <p className="text-slate-500 text-sm">No Plex servers discovered.</p>
                  ) : (
                    <select
                      id="source-plex-server-select"
                      value={serverValue}
                      onChange={handleServerChange}
                      disabled={selecting}
                      className="w-full bg-slate-800 border border-slate-700 text-slate-100 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-emerald-400 disabled:opacity-60"
                    >
                      <option value={UNSET_SERVER_VALUE}>Choose a Plex server</option>
                      {plexServers.map((server) => (
                        <option key={server.server_id} value={server.server_id}>
                          {server.name}
                        </option>
                      ))}
                    </select>
                  )}
                  <p className="text-slate-500 text-xs">
                    Library rescans use this server. The Plex account can also be changed later in
                    Settings → Plex.
                  </p>
                </div>
              )}

              <div className="flex items-start gap-2 border-t border-slate-700 pt-2">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 mt-0.5 flex-shrink-0" />
                <p className="text-slate-500 text-xs">
                  The Plex token is stored encrypted at rest and is never sent back to this
                  browser.
                </p>
              </div>
            </div>
          )}

          <div>
            <label className="block text-sm font-medium text-slate-300 mb-2">
              Media path
            </label>
            <input
              type="text"
              value={formData.base_path}
              onChange={(e) => setFormData({ ...formData, base_path: e.target.value })}
              placeholder="/media/movies"
              className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
            />
            <p className="text-slate-500 text-xs mt-1">
              Folder inside the MetaDatarr container that holds the library folders.
            </p>
          </div>

          <div className="flex gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 bg-slate-900 hover:bg-slate-700 text-slate-300 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="flex-1 px-4 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
            >
              {submitting ? 'Saving...' : source ? 'Update' : 'Add'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default SourcesPage
