import React, { useState, useEffect } from 'react'
import { Film, Tv, RefreshCw, CheckCircle, Filter } from 'lucide-react'
import PosterGrid from '../components/PosterGrid'
import { listSources, listMatches } from '../api'

function MatchesPage({ importTick = 0 }) {
  const [sources, setSources] = useState([])
  const [selectedSource, setSelectedSource] = useState(null)
  const [mediaType, setMediaType] = useState('movie')
  const [filter, setFilter] = useState('all')
  const [matches, setMatches] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    loadSources()
  }, [])

  useEffect(() => {
    if (selectedSource) {
      loadMatches()
    }
  }, [selectedSource, mediaType])

  const loadSources = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await listSources()
      setSources(data)
      if (data.length > 0 && !selectedSource) {
        setSelectedSource(data[0].id)
      }
    } catch (err) {
      console.error('Failed to load sources:', err)
      setError('Failed to load sources. ' + (err.message || 'Unknown error'))
    } finally {
      setLoading(false)
    }
  }

  const loadMatches = async () => {
    if (!selectedSource) return
    
    setRefreshing(true)
    try {
      const data = await listMatches(selectedSource, mediaType)
      setMatches(data)
    } catch (err) {
      console.error('Failed to load matches:', err)
    } finally {
      setRefreshing(false)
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
        <Film className="w-16 h-16 text-slate-600 mx-auto mb-4" />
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

  if (sources.length === 0) {
    return (
      <div className="text-center py-12">
        <Film className="w-16 h-16 text-slate-600 mx-auto mb-4" />
        <h2 className="text-xl font-semibold text-slate-300 mb-2">No Sources Configured</h2>
        <p className="text-slate-400 mb-6">Add a media source to start matching.</p>
      </div>
    )
  }

  return (
    <div>
      {/* Source + Media Type + Filter Controls */}
      <div className="bg-slate-800 rounded-lg p-4 border border-slate-700 mb-6">
        <div className="flex flex-wrap items-center gap-4">
          {/* Source Selector */}
          <div className="flex-1 min-w-[200px]">
            <label className="block text-sm font-medium text-slate-400 mb-1">
              Source
            </label>
            <select
              value={selectedSource || ''}
              onChange={(e) => setSelectedSource(Number(e.target.value))}
              className="w-full min-h-[44px] md:min-h-0 px-3 py-2 bg-slate-900 border border-slate-600 rounded-lg text-slate-200 focus:outline-none focus:border-emerald-500 transition-colors"
            >
              {sources.map((source) => (
                <option key={source.id} value={source.id}>
                  {source.name} ({source.source_type})
                </option>
              ))}
            </select>
          </div>

          {/* Media Type Toggle */}
          <div>
            <label className="block text-sm font-medium text-slate-400 mb-1">
              Type
            </label>
            <div className="flex gap-1 bg-slate-900 rounded-lg p-1 border border-slate-600">
              <button
                onClick={() => setMediaType('movie')}
                className={`flex items-center gap-1.5 min-h-[44px] md:min-h-0 px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                  mediaType === 'movie'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Film className="w-4 h-4" />
                Movies
              </button>
              <button
                onClick={() => setMediaType('tv')}
                className={`flex items-center gap-1.5 min-h-[44px] md:min-h-0 px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                  mediaType === 'tv'
                    ? 'bg-emerald-500 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Tv className="w-4 h-4" />
                TV Shows
              </button>
            </div>
          </div>

          {/* Filter Toggle */}
          <div>
            <label className="block text-sm font-medium text-slate-400 mb-1">
              Filter
            </label>
            <div className="flex gap-1 bg-slate-900 rounded-lg p-1 border border-slate-600">
              {[
                { key: 'all', label: 'All' },
                { key: 'matched', label: 'Matched' },
                { key: 'unmatched', label: 'Unmatched' },
              ].map((opt) => (
                <button
                  key={opt.key}
                  onClick={() => setFilter(opt.key)}
                  className={`filter-chip min-h-[44px] md:min-h-0 min-w-[44px] md:min-w-0 px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                    filter === opt.key
                      ? 'bg-emerald-500 text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Refresh */}
          <div className="self-end">
            <button
              onClick={loadMatches}
              disabled={refreshing}
              className="refresh-icon-button flex items-center gap-1.5 min-h-[44px] md:min-h-0 min-w-[44px] md:min-w-0 px-3 py-2 bg-slate-900 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-600 transition-colors disabled:opacity-50"
              title="Refresh matches"
            >
              <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>
      </div>

      {/* Matches Stats */}
      <div className="bg-slate-800 rounded-lg p-4 border border-slate-700 mb-6">
        <div className="flex items-center gap-2">
          <CheckCircle className="w-5 h-5 text-emerald-400" />
          <span className="text-slate-300">
            {matches.length} {mediaType === 'movie' ? 'movies' : 'TV shows'} matched
          </span>
          {filter !== 'all' && (
            <span className="text-slate-500 text-sm ml-2">
              (showing: {filter})
            </span>
          )}
        </div>
      </div>

      {/* Poster Grid */}
      <PosterGrid
        sourceId={selectedSource}
        mediaType={mediaType}
        filter={filter}
        importTick={importTick}
        key={`${selectedSource}-${mediaType}-${filter}`}
      />
    </div>
  )
}

export default MatchesPage
