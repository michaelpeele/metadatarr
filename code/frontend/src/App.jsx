import React, { useState, useEffect } from 'react'
import { Database, Key, Server, Settings, Film, Tv, FolderOpen, LogOut, Menu, X } from 'lucide-react'
import SettingsPage from './pages/SettingsPage'
import MatchesPage from './pages/MatchesPage'
import SourcesPage from './pages/SourcesPage'
import ApiKeySetup from './components/ApiKeySetup'
import LoginPage from './components/LoginPage'
import ImportBanner from './components/ImportBanner'
import {
  getApiKey,
  setApiKey,
  setOnUnauthorized,
  getAuthStatus,
  setAuthRequired,
  logout,
} from './api'

const PAGE_IDS = ['matches', 'sources', 'settings']
const DEFAULT_PAGE = 'matches'

function readPageFromHash() {
  const raw = window.location.hash.replace(/^#/, '').replace(/^\//, '')
  const id = raw.split('?')[0]
  return PAGE_IDS.includes(id) ? id : DEFAULT_PAGE
}

function App() {
  const [currentPage, setCurrentPage] = useState(() => readPageFromHash())
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)
  const [hasApiKey, setHasApiKey] = useState(false)
  const [authRequired, setAuthRequiredState] = useState(true)
  const [apiRequired, setApiRequired] = useState(true)
  const [loginRequired, setLoginRequired] = useState(false)
  const [authenticated, setAuthenticated] = useState(false)
  const [importTick, setImportTick] = useState(0)
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    let mounted = true
    const params = new URLSearchParams(window.location.search)
    if (params.has('key')) {
      const raw = params.get('key')
      setApiKey(raw.trim())
      params.delete('key')
      const query = params.toString()
      window.history.replaceState(
        null,
        '',
        window.location.pathname + (query ? '?' + query : '') + window.location.hash,
      )
    }

    const initialize = async () => {
      try {
        const status = await getAuthStatus()
        const required = status?.auth_required !== false
        if (!mounted) return
        setAuthRequired(required)
        setAuthRequiredState(required)
        setApiRequired(status?.api_required !== false)
        setLoginRequired(status?.login_required === true)
        setAuthenticated(status?.authenticated === true)
        setHasApiKey(required ? !!getApiKey() : true)
      } catch (err) {
        console.error('Auth status check failed:', err)
        if (!mounted) return
        setAuthRequired(true)
        setAuthRequiredState(true)
        setApiRequired(true)
        setHasApiKey(!!getApiKey())
      } finally {
        if (mounted) setLoading(false)
      }
    }

    initialize()
    checkHealth()
    setOnUnauthorized(() => {
      setAuthRequired(true)
      setAuthRequiredState(true)
      setAuthenticated(false)
      setHasApiKey(false)
    })
    return () => {
      mounted = false
      setOnUnauthorized(null)
    }
  }, [])

  useEffect(() => {
    const handleHashChange = () => setCurrentPage(readPageFromHash())
    window.addEventListener('hashchange', handleHashChange)
    return () => window.removeEventListener('hashchange', handleHashChange)
  }, [])

  const showPage = (page) => {
    setCurrentPage(page)
    setMenuOpen(false)
    const target = `#${page}`
    if (window.location.hash !== target) {
      window.location.hash = page
    }
  }

  const checkHealth = async () => {
    try {
      const res = await fetch('/api/health')
      const data = await res.json()
      setHealth(data)
    } catch (err) {
      console.error('Health check failed:', err)
    }
  }

  const handleApiKeySet = () => {
    setHasApiKey(true)
  }

  const handleLogin = () => {
    setAuthenticated(true)
    setAuthRequiredState(false)
    setHasApiKey(true)
    setAuthRequired(false)
  }

  const handleSignOut = async () => {
    try {
      await logout()
    } catch (err) {
      console.error('Sign out failed:', err)
    }
    setAuthenticated(false)
    setAuthRequired(true)
    setAuthRequiredState(true)
    setHasApiKey(false)
  }

  if (loading) {
    return null
  }

  if (loginRequired && !authenticated) {
    return <LoginPage onLogin={handleLogin} />
  }

  if (authRequired && !hasApiKey) {
    return <ApiKeySetup onKeySet={handleApiKeySet} />
  }

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100">
      <header className="app-header bg-slate-800 border-b border-slate-700">
        <div className="max-w-7xl mx-auto px-4 py-4">
          <div className="flex flex-wrap items-center justify-between">
            <div className="flex items-center gap-3">
              <Database className="w-8 h-8 text-emerald-400" />
              <div>
                <h1 className="text-lg sm:text-2xl font-bold">MetaDatarr</h1>
                <div className="flex items-center gap-2 mt-1">
                  <span className="hidden sm:inline text-sm text-slate-400">Phase 1 MVP</span>
                  {health && (
                    <div className="hidden sm:flex items-center gap-1">
                      <div className="w-2 h-2 rounded-full bg-emerald-400"></div>
                      <span className="text-xs text-emerald-400">Online</span>
                    </div>
                  )}
                  {!apiRequired && (
                    <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 text-xs">
                      Auth disabled
                    </span>
                  )}
                </div>
              </div>
            </div>

            <nav className="hidden sm:flex gap-2">
              <button
                onClick={() => showPage('matches')}
                aria-label="Matches"
                title="Matches"
                className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
                  currentPage === 'matches'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-700'
                }`}
              >
                <Film className="w-4 h-4" />
                <span className="hidden sm:inline">Matches</span>
              </button>
              <button
                onClick={() => showPage('sources')}
                aria-label="Sources"
                title="Sources"
                className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
                  currentPage === 'sources'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-700'
                }`}
              >
                <FolderOpen className="w-4 h-4" />
                <span className="hidden sm:inline">Sources</span>
              </button>
              <button
                onClick={() => showPage('settings')}
                aria-label="Settings"
                title="Settings"
                className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
                  currentPage === 'settings'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-700'
                }`}
              >
                <Settings className="w-4 h-4" />
                <span className="hidden sm:inline">Settings</span>
              </button>
              {loginRequired && authenticated && (
                <button
                  onClick={handleSignOut}
                  aria-label="Sign out"
                  title="Sign out"
                  className="flex items-center gap-2 px-4 py-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-700 transition-colors"
                >
                  <LogOut className="w-4 h-4" />
                  <span className="hidden sm:inline">Sign out</span>
                </button>
              )}
            </nav>
            <button
              type="button"
              aria-label={menuOpen ? 'Close menu' : 'Open menu'}
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((open) => !open)}
              className="sm:hidden flex items-center justify-center px-4 py-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-700 transition-colors"
            >
              {menuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
            </button>
          </div>
          {menuOpen && (
            <nav aria-label="Mobile navigation" className="sm:hidden flex flex-col gap-2 mt-4">
              <button
                onClick={() => showPage('matches')}
                aria-label="Matches"
                title="Matches"
                className={`flex items-center justify-center px-4 py-2 rounded-lg transition-colors ${
                  currentPage === 'matches'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-700'
                }`}
              >
                <Film className="w-4 h-4" />
              </button>
              <button
                onClick={() => showPage('sources')}
                aria-label="Sources"
                title="Sources"
                className={`flex items-center justify-center px-4 py-2 rounded-lg transition-colors ${
                  currentPage === 'sources'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-700'
                }`}
              >
                <FolderOpen className="w-4 h-4" />
              </button>
              <button
                onClick={() => showPage('settings')}
                aria-label="Settings"
                title="Settings"
                className={`flex items-center justify-center px-4 py-2 rounded-lg transition-colors ${
                  currentPage === 'settings'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-700'
                }`}
              >
                <Settings className="w-4 h-4" />
              </button>
              {loginRequired && authenticated && (
                <button
                  onClick={handleSignOut}
                  aria-label="Sign out"
                  title="Sign out"
                  className="flex items-center justify-center px-4 py-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-700 transition-colors"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              )}
            </nav>
          )}
        </div>
      </header>

      <ImportBanner onProgress={() => setImportTick((n) => n + 1)} />

      <main className="app-main max-w-7xl mx-auto px-4">
        {currentPage === 'matches' && <MatchesPage importTick={importTick} />}
        {currentPage === 'sources' && <SourcesPage />}
        {currentPage === 'settings' && <SettingsPage onApiKeyCleared={() => setHasApiKey(false)} authDisabled={!apiRequired} />}
      </main>
    </div>
  )
}

export default App
