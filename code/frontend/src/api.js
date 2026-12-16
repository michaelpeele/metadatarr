// API client for MetaDatarr backend

const API_BASE = '/api/v1'

// --- Unauthorized callback (set by App.jsx to bounce back to setup) ---
let _onUnauthorized = null
export const setOnUnauthorized = (cb) => { _onUnauthorized = cb }

let _authRequired = true
export const setAuthRequired = (v) => { _authRequired = v }
export const isAuthRequired = () => _authRequired

// Get API key from localStorage
export const getApiKey = () => {
  return localStorage.getItem('metadatarr_api_key')
}

// Set API key in localStorage
export const setApiKey = (key) => {
  localStorage.setItem('metadatarr_api_key', key)
}

// Clear API key from localStorage
export const clearApiKey = () => {
  localStorage.removeItem('metadatarr_api_key')
}

// Validate a key against the backend (used by ApiKeySetup before accepting)
export const validateKey = async (key) => {
  const response = await fetch(`${API_BASE}/auth/keys/status`, {
    headers: { 'Authorization': `Bearer ${key}` },
  })
  if (!response.ok) return false
  const data = await response.json()
  return data.active === true
}

// Generic fetch wrapper with auth
const apiFetch = async (endpoint, options = {}) => {
  const apiKey = getApiKey()
  
  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  }
  
  if (apiKey && _authRequired) {
    headers['Authorization'] = `Bearer ${apiKey}`
  }
  
  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  })
  
  if (!response.ok) {
    if (response.status === 401) {
      if (_authRequired) {
        clearApiKey()
        if (_onUnauthorized) _onUnauthorized()
      }
      throw new Error('Unauthorized - Invalid or missing API key')
    }
    const error = await response.json().catch(() => ({ detail: 'Request failed' }))
    throw new Error(error.detail || `HTTP ${response.status}`)
  }
  
  if (response.status === 204) {
    return null
  }
  
  return response.json()
}

// Auth endpoints
export const getAuthStatus = async () => {
  const response = await fetch(`${API_BASE}/auth/status`)
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }
  return response.json()
}
export const login = async (username, password) => {
  const response = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Login failed' }))
    throw new Error(error.detail || `HTTP ${response.status}`)
  }
  return response.json()
}

export const logout = async () => {
  const response = await fetch(`${API_BASE}/auth/logout`, { method: 'POST' })
  if (!response.ok && response.status !== 204) {
    throw new Error(`HTTP ${response.status}`)
  }
  return null
}

export const createApiKey = () => apiFetch('/auth/keys', { method: 'POST' })
export const getKeyStatus = () => apiFetch('/auth/keys/status')
export const revokeApiKey = () => apiFetch('/auth/keys', { method: 'DELETE' })
export const rotateApiKey = () => apiFetch('/auth/keys/rotate', { method: 'POST' })

// Source endpoints
export const listSources = () => apiFetch('/sources')
export const getSource = (id) => apiFetch(`/sources/${id}`)
export const createSource = (data) => apiFetch('/sources', {
  method: 'POST',
  body: JSON.stringify(data),
})
export const updateSource = (id, data) => apiFetch(`/sources/${id}`, {
  method: 'PATCH',
  body: JSON.stringify(data),
})
export const deleteSource = (id) => apiFetch(`/sources/${id}`, { method: 'DELETE' })
export const getSourceFolders = (id, path = '') => {
  const query = path ? `?${new URLSearchParams({ path })}` : ''
  return apiFetch(`/sources/${id}/folders${query}`)
}

// Match endpoints
export const searchMatches = (query, mediaType, year, provider) => {
  const params = new URLSearchParams({ q: query, media_type: mediaType })
  if (year) params.append('year', year)
  if (provider) params.append('provider', provider)
  return apiFetch(`/matches/search?${params}`)
}

export const listMatches = (sourceId, mediaType) => {
  const params = new URLSearchParams()
  if (sourceId) params.append('source_id', sourceId)
  if (mediaType) params.append('media_type', mediaType)
  return apiFetch(`/matches?${params}`)
}

export const getSourceItems = (sourceId, mediaType = 'movie', filter = 'all') => {
  const params = new URLSearchParams({
    media_type: mediaType,
    filter: filter,
  })
  return apiFetch(`/sources/${sourceId}/items?${params}`)
}

export const createMatch = (data) => apiFetch('/matches', {
  method: 'POST',
  body: JSON.stringify(data),
})

export const deleteMatch = (id) => apiFetch(`/matches/${id}`, { method: 'DELETE' })

export const unmatchByFolder = (sourceId, mediaType, folderPath) => {
  const params = new URLSearchParams({
    source_id: sourceId,
    media_type: mediaType,
    local_folder_path: folderPath,
  })
  return apiFetch(`/matches/unmatch?${params}`, { method: 'POST' })
}

// Settings endpoints
export const getSettings = () => apiFetch('/settings')
export const updateSettings = (data) => apiFetch('/settings', {
  method: 'PATCH',
  body: JSON.stringify(data),
})
export const cleanupCache = () => apiFetch('/settings/cache/cleanup', { method: 'POST' })
export const getCacheStats = () => apiFetch('/settings/cache/stats')
export const purgeCache = () => apiFetch('/settings/cache/purge', { method: 'POST' })
export const testProviderConnection = (provider) => apiFetch(`/settings/providers/${provider}/test`, { method: 'POST' })

// Webhook endpoints
export const listWebhooks = () => apiFetch('/webhooks')
export const createWebhook = (data) => apiFetch('/webhooks', {
  method: 'POST',
  body: JSON.stringify(data),
})
export const updateWebhook = (id, data) => apiFetch(`/webhooks/${id}`, {
  method: 'PATCH',
  body: JSON.stringify(data),
})
export const deleteWebhook = (id) => apiFetch(`/webhooks/${id}`, { method: 'DELETE' })
export const testWebhook = (id) => apiFetch(`/webhooks/${id}/test`, { method: 'POST' })

// Plex endpoints
export const getPlexStatus = () => apiFetch('/plex/status')
export const getPlexServers = () => apiFetch('/plex/servers')
export const selectPlexServer = (serverId) => apiFetch('/plex/servers/select', {
  method: 'POST',
  body: JSON.stringify({ server_id: serverId }),
})
export const startPlexOAuth = () => apiFetch('/plex/oauth/start', { method: 'POST' })
export const pollPlexOAuth = (pinId) => apiFetch(`/plex/oauth/poll/${pinId}`)

// Bulk metadata import endpoints
export const startBulkImport = () => apiFetch('/import/start', { method: 'POST' })
export const getBulkImportStatus = () => apiFetch('/import/status')
