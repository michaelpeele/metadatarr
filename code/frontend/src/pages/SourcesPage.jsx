import React, { useState, useEffect } from 'react'
import { Plus, FolderOpen, Trash2, Edit2, X, Check } from 'lucide-react'
import { listSources, createSource, updateSource, deleteSource } from '../api'

function SourcesPage() {
  const [sources, setSources] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [showAddModal, setShowAddModal] = useState(false)
  const [editingSource, setEditingSource] = useState(null)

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
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {sources.map((source) => (
            <div
              key={source.id}
              className="bg-slate-800 rounded-lg border border-slate-700 p-4 hover:border-slate-600 transition-colors"
            >
              <div className="flex items-start justify-between mb-3">
                <div className="flex items-center gap-2">
                  <FolderOpen className="w-5 h-5 text-emerald-400" />
                  <h3 className="font-semibold text-slate-100">{source.name}</h3>
                </div>
                <div className="flex gap-1">
                  <button
                    onClick={() => setEditingSource(source)}
                    className="p-1 text-slate-400 hover:text-emerald-400 transition-colors"
                  >
                    <Edit2 className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => handleDelete(source.id)}
                    className="p-1 text-slate-400 hover:text-red-400 transition-colors"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <div className="space-y-2">
                <div>
                  <span className="text-slate-500 text-sm">Type:</span>
                  <span className="text-slate-300 text-sm ml-2 capitalize">{source.source_type}</span>
                </div>
                {source.base_path && (
                  <div>
                    <span className="text-slate-500 text-sm">Path:</span>
                    <p className="text-slate-300 text-sm mt-1 font-mono break-all">
                      {source.base_path}
                    </p>
                  </div>
                )}
                {source.api_url && (
                  <div>
                    <span className="text-slate-500 text-sm">URL:</span>
                    <p className="text-slate-300 text-sm mt-1 font-mono break-all">
                      {source.api_url}
                    </p>
                  </div>
                )}
              </div>
            </div>
          ))}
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
    api_url: source?.api_url || '',
    api_key: source?.api_key || '',
  })
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()

    if (!formData.name) {
      alert('Name is required')
      return
    }

    setSubmitting(true)
    try {
      if (source) {
        await updateSource(source.id, formData)
      } else {
        await createSource(formData)
      }
      onSuccess()
    } catch (err) {
      console.error('Failed to save source:', err)
      alert(err.message || 'Failed to save source')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-slate-800 rounded-lg border border-slate-700 w-full max-w-md">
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
            <label className="block text-sm font-medium text-slate-300 mb-2">
              Source Type
            </label>
            <select
              value={formData.source_type}
              onChange={(e) => setFormData({ ...formData, source_type: e.target.value })}
              className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-emerald-500"
            >
              <option value="plex">Plex</option>
              <option value="jellyfin">Jellyfin</option>
              <option value="emby">Emby</option>
              <option value="local">Local Filesystem</option>
            </select>
          </div>

          {formData.source_type === 'local' ? (
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">
                Base Path
              </label>
              <input
                type="text"
                value={formData.base_path}
                onChange={(e) => setFormData({ ...formData, base_path: e.target.value })}
                placeholder="/mnt/media/movies"
                className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
              />
            </div>
          ) : (
            <>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">
                  API URL
                </label>
                <input
                  type="text"
                  value={formData.api_url}
                  onChange={(e) => setFormData({ ...formData, api_url: e.target.value })}
                  placeholder="http://plex.local:32400"
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">
                  {formData.source_type === 'plex' ? 'Plex API Token' :
                   formData.source_type === 'jellyfin' ? 'Jellyfin API Key' :
                   formData.source_type === 'emby' ? 'Emby API Key' :
                   'API Key / Token'}
                </label>
                <input
                  type="password"
                  value={formData.api_key}
                  onChange={(e) => setFormData({ ...formData, api_key: e.target.value })}
                  placeholder={
                    formData.source_type === 'plex' ? 'X-Plex-Token' :
                    formData.source_type === 'jellyfin' ? 'Enter Jellyfin API key' :
                    formData.source_type === 'emby' ? 'Enter Emby API key' :
                    'Enter API key'
                  }
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                />
                <p className="text-slate-500 text-xs mt-1">
                  {formData.source_type === 'plex' && 'Found in Plex Settings → Authorized Devices, or use plex.tv/link for OAuth.'}
                  {formData.source_type === 'jellyfin' && 'Found in Jellyfin Dashboard → API Keys.'}
                  {formData.source_type === 'emby' && 'Found in Emby Dashboard → API Keys.'}
                </p>
              </div>
            </>
          )}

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
