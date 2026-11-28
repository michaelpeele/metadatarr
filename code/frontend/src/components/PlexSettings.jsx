import React, { useState, useEffect, useRef } from 'react'
import { Link2, ShieldCheck, AlertCircle, CheckCircle } from 'lucide-react'
import {
  getPlexStatus,
  getPlexServers,
  selectPlexServer,
  startPlexOAuth,
  pollPlexOAuth,
} from '../api'

const POLL_INTERVAL_MS = 2000
const MAX_ATTEMPTS = 150
const UNSET_SERVER_VALUE = ''

function PlexSettings() {
  const [linked, setLinked] = useState(false)
  const [loading, setLoading] = useState(true)
  const [linking, setLinking] = useState(false)
  const [polling, setPolling] = useState(false)
  const [authUrl, setAuthUrl] = useState(null)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [servers, setServers] = useState([])
  const [serversLoading, setServersLoading] = useState(false)
  const [selectedServer, setSelectedServer] = useState(null)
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

  useEffect(() => {
    mounted.current = true
    getPlexStatus()
      .then((data) => {
        if (mounted.current) {
          setLinked(data.linked === true)
          setSelectedServer(data.selected_server ?? null)
        }
      })
      .catch((err) => {
        if (mounted.current) setError(err.message || 'Failed to load Plex link status')
      })
      .finally(() => {
        if (mounted.current) setLoading(false)
      })

    return () => {
      mounted.current = false
      pollingRef.current = false
      clearTimer()
    }
  }, [])

  useEffect(() => {
    if (!linked) {
      setServers([])
      return undefined
    }

    let cancelled = false
    setServersLoading(true)
    getPlexServers()
      .then((data) => {
        if (cancelled || !mounted.current) return
        setServers(Array.isArray(data?.servers) ? data.servers : [])
      })
      .catch((err) => {
        if (cancelled || !mounted.current) return
        setError(err.message || 'Failed to load Plex servers')
      })
      .finally(() => {
        if (cancelled || !mounted.current) return
        setServersLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [linked])

  const handleServerChange = async (event) => {
    const serverId = event.target.value
    if (!serverId) return

    setError(null)
    setMessage(null)
    setSelecting(true)

    try {
      await selectPlexServer(serverId)
      const next = await getPlexStatus()
      if (!mounted.current) return
      setSelectedServer(next.selected_server ?? serverId)
      setMessage('Plex server updated.')
    } catch (err) {
      if (mounted.current) setError(err.message || 'Failed to select Plex server')
    } finally {
      if (mounted.current) setSelecting(false)
    }
  }

  const handleLink = async () => {
    setError(null)
    setMessage(null)
    setAuthUrl(null)
    setLinking(true)
    setPolling(true)
    pollingRef.current = true

    try {
      const { auth_url, pin_id } = await startPlexOAuth()
      if (!mounted.current) return
      setAuthUrl(auth_url)

      const popup = window.open(auth_url, 'plex-auth', 'width=800,height=700')
      if (!popup) {
        setError('Your browser blocked the Plex sign-in window. Use the fallback link below to continue.')
      }

      // Poll for up to ~5 minutes (150 × 2s).
      for (let attempt = 0; attempt < MAX_ATTEMPTS && pollingRef.current; attempt++) {
        await wait(POLL_INTERVAL_MS)
        if (!pollingRef.current || !mounted.current) return

        const result = await pollPlexOAuth(pin_id)
        if (!mounted.current || !pollingRef.current) return
        if (result.linked !== true) continue

        pollingRef.current = false
        clearTimer()
        const next = await getPlexStatus()
        if (!mounted.current) return
        setLinked(next.linked === true)
        setSelectedServer(next.selected_server ?? null)
        setAuthUrl(null)
        setError(null)
        setMessage('Plex account linked.')
        return
      }

      if (pollingRef.current && mounted.current) {
        setError('Plex authorization timed out. Try linking again.')
      }
    } catch (err) {
      if (mounted.current) setError(err.message || 'Failed to link Plex account')
    } finally {
      pollingRef.current = false
      clearTimer()
      if (mounted.current) {
        setPolling(false)
        setLinking(false)
      }
    }
  }

  const selectedServerValue =
    selectedServer && servers.some((server) => server.server_id === selectedServer)
      ? selectedServer
      : UNSET_SERVER_VALUE

  if (loading) {
    return (
      <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
        <div className="flex items-center justify-center h-24">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-emerald-400"></div>
        </div>
      </div>
    )
  }

  return (
    <div className="bg-slate-800 rounded-lg border border-slate-700 p-6">
      <div className="flex items-center gap-2 mb-4">
        <Link2 className="w-5 h-5 text-emerald-400" />
        <h3 className="text-lg font-semibold text-slate-100">Plex</h3>
      </div>

      <p className="text-slate-400 text-sm mb-4">
        Link a Plex account so MetaDatarr can trigger Plex library rescans after metadata and
        symlink changes.
      </p>

      {error && (
        <div className="mb-4 p-3 rounded-lg border flex items-center gap-2 bg-red-500/10 border-red-500 text-red-400 text-sm">
          <AlertCircle className="w-5 h-5" />
          {error}
        </div>
      )}

      {message && (
        <div className="mb-4 p-3 rounded-lg border flex items-center gap-2 bg-emerald-500/10 border-emerald-500 text-emerald-400 text-sm">
          <CheckCircle className="w-5 h-5" />
          {message}
        </div>
      )}

      {!linked ? (
        <div className="space-y-4">
          <div className="p-4 bg-slate-900 rounded-lg">
            <div className="flex items-center justify-between">
              <span className="text-slate-400 text-sm">Plex account</span>
              <span className="text-slate-300 text-sm">Not linked</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={handleLink}
              disabled={linking}
              className="px-4 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
            >
              {linking ? 'Waiting for Plex…' : 'Link Plex account'}
            </button>
            {linking && (
              <span className="text-slate-500 text-sm">
                Complete the sign-in in the Plex window. This page updates automatically.
              </span>
            )}
          </div>

          {authUrl && (
            <p className="text-slate-500 text-sm">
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
        <div className="space-y-4">
          <div className="p-4 bg-slate-900 rounded-lg flex items-center justify-between">
            <span className="text-slate-400 text-sm">Plex account</span>
            <span className="px-2 py-1 bg-emerald-500/20 text-emerald-400 text-xs rounded">
              Linked
            </span>
          </div>
          <p className="text-emerald-400 text-sm">Plex account linked.</p>

          <div className="p-4 bg-slate-900 rounded-lg">
            <label
              htmlFor="plex-server-select"
              className="block text-slate-400 text-sm mb-2"
            >
              Plex server
            </label>
            {serversLoading ? (
              <p className="text-slate-500 text-sm">Loading servers…</p>
            ) : servers.length === 0 ? (
              <p className="text-slate-500 text-sm">No Plex servers discovered.</p>
            ) : (
              <select
                id="plex-server-select"
                value={selectedServerValue}
                onChange={handleServerChange}
                disabled={selecting}
                className="w-full bg-slate-800 border border-slate-700 text-slate-100 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-emerald-400 disabled:opacity-60"
              >
                <option value={UNSET_SERVER_VALUE}>Choose a Plex server</option>
                {servers.map((server) => (
                  <option key={server.server_id} value={server.server_id}>
                    {server.name}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      )}

      <div className="mt-4 p-3 bg-slate-900 rounded-lg border border-slate-700 flex items-start gap-2">
        <ShieldCheck className="w-4 h-4 text-emerald-400 mt-0.5 flex-shrink-0" />
        <p className="text-slate-500 text-xs">
          The Plex token is stored encrypted at rest on the server and is never sent back to this
          browser.
        </p>
      </div>
    </div>
  )
}

export default PlexSettings