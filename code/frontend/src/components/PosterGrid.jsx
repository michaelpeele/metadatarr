import React, { useState, useEffect } from 'react'
import { Film, Tv, Search, X, Link2, Unlink } from 'lucide-react'
import MatchModal from './MatchModal'
import { getSourceItems, deleteMatch, unmatchByFolder } from '../api'

function PosterGrid({ sourceId, mediaType, filter, importTick = 0 }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selectedItem, setSelectedItem] = useState(null)
  const [showMatchModal, setShowMatchModal] = useState(false)
  const [unmatchingId, setUnmatchingId] = useState(null)
  const [unmatchError, setUnmatchError] = useState(null)
  const [stats, setStats] = useState({ total: 0, matched: 0, unmatched: 0 })

  const loadItems = async (silent = false) => {
    if (!silent) setLoading(true)
    setError(null)
    try {
      const data = await getSourceItems(sourceId, mediaType, filter)
      setItems(data.items || [])
      setStats({
        total: data.total_items,
        matched: data.matched_count,
        unmatched: data.unmatched_count,
      })
    } catch (err) {
      console.error('Failed to load items:', err)
      setError(err.message || 'Failed to load items')
    } finally {
      if (!silent) setLoading(false)
    }
  }

  useEffect(() => {
    loadItems()
  }, [sourceId, mediaType, filter])

  // Silent refresh while a bulk import caches new posters.
  const firstTick = React.useRef(true)
  useEffect(() => {
    if (firstTick.current) {
      firstTick.current = false
      return
    }
    if (importTick > 0) loadItems(true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [importTick])

  const handleMatch = (item) => {
    setSelectedItem(item)
    setShowMatchModal(true)
  }

  const handleMatchComplete = () => {
    setShowMatchModal(false)
    setSelectedItem(null)
    loadItems()
  }

  const handleUnmatch = async (item) => {
    if (!item.match_id) return
    if (!confirm(`Unmatch "${item.title}"?`)) return

    setUnmatchingId(item.id)
    setUnmatchError(null)
    try {
      await deleteMatch(item.match_id)
      await loadItems()
    } catch (err) {
      console.error('Failed to unmatch:', err)
      setUnmatchError(err.message || 'Failed to unmatch item')
    } finally {
      setUnmatchingId(null)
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
        <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-slate-700 mb-4">
          <Film className="w-8 h-8 text-red-400" />
        </div>
        <h3 className="text-lg font-medium text-red-400 mb-2">Error Loading Items</h3>
        <p className="text-slate-400 text-sm mb-4">{error}</p>
        <button
          onClick={loadItems}
          className="px-4 py-2 bg-emerald-500 hover:bg-emerald-600 text-white rounded-lg text-sm font-medium transition-colors"
        >
          Retry
        </button>
      </div>
    )
  }

  if (items.length === 0) {
    return (
      <div className="text-center py-12">
        <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-slate-700 mb-4">
          {mediaType === 'movie' ? (
            <Film className="w-8 h-8 text-slate-400" />
          ) : (
            <Tv className="w-8 h-8 text-slate-400" />
          )}
        </div>
        <h3 className="text-lg font-medium text-slate-300 mb-2">
          {filter === 'matched'
            ? 'No Matched Items'
            : filter === 'unmatched'
            ? 'No Unmatched Items'
            : 'No Items Found'}
        </h3>
        <p className="text-slate-400 text-sm max-w-md mx-auto">
          {filter === 'matched'
            ? 'No items in this source have been matched yet.'
            : filter === 'unmatched'
            ? 'All items in this source have been matched.'
            : 'No media folders found in the source path. Make sure the source path is correctly configured and contains media folders.'}
        </p>
      </div>
    )
  }

  return (
    <>
      {unmatchError && (
        <div className="mb-4 p-3 rounded-lg bg-red-500/10 border border-red-500 text-red-400 text-sm">
          {unmatchError}
        </div>
      )}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
        {items.map((item) => (
          <div
            key={item.id}
            className="group relative bg-slate-800 rounded-lg overflow-hidden border border-slate-700 hover:border-emerald-500/50 transition-all duration-200"
          >
            {/* Poster / Placeholder */}
            <div className="aspect-[2/3] bg-slate-900 relative">
              {item.poster_path ? (
                <img
                  src={item.poster_path}
                  alt={item.title}
                  className="w-full h-full object-cover"
                  loading="lazy"
                />
              ) : (
                <div className="w-full h-full flex flex-col items-center justify-center p-4">
                  {mediaType === 'movie' ? (
                    <Film className="w-10 h-10 text-slate-600 mb-2" />
                  ) : (
                    <Tv className="w-10 h-10 text-slate-600 mb-2" />
                  )}
                  <span className="text-slate-500 text-xs text-center leading-tight line-clamp-3">
                    {item.title}
                  </span>
                </div>
              )}

              {/* Match status badge */}
              {item.matched ? (
                <div className="absolute top-2 left-2 flex items-center gap-1 bg-emerald-500/90 text-white text-xs font-medium px-2 py-1 rounded">
                  <Link2 className="w-3 h-3" />
                  Matched
                </div>
              ) : (
                <div className="absolute top-2 left-2 flex items-center gap-1 bg-amber-500/90 text-white text-xs font-medium px-2 py-1 rounded">
                  <Unlink className="w-3 h-3" />
                  Unmatched
                </div>
              )}

              {/* Hover overlay */}
              <div className="poster-actions absolute inset-0 bg-black/60 opacity-0 group-hover:opacity-100 transition-opacity duration-200 flex items-center justify-center gap-2">
                {!item.matched ? (
                  <button
                    onClick={() => handleMatch(item)}
                    className="flex items-center gap-1 px-3 py-2 min-h-[44px] min-w-[44px] bg-emerald-500 hover:bg-emerald-600 text-white rounded-lg text-sm font-medium transition-colors"
                  >
                    <Search className="w-4 h-4" />
                    Match
                  </button>
                ) : (
                  <button
                    onClick={() => handleUnmatch(item)}
                    disabled={unmatchingId === item.id}
                    className="flex items-center gap-1 px-3 py-2 min-h-[44px] min-w-[44px] bg-red-500 hover:bg-red-600 disabled:bg-slate-600 text-white rounded-lg text-sm font-medium transition-colors"
                  >
                    <X className={`w-4 h-4 ${unmatchingId === item.id ? 'animate-spin' : ''}`} />
                    {unmatchingId === item.id ? 'Removing...' : 'Unmatch'}
                  </button>
                )}
              </div>
            </div>

            {/* Info */}
            <div className="p-3">
              <h4 className="text-sm font-medium text-slate-200 truncate" title={item.title}>
                {item.title}
              </h4>
              <div className="flex items-center gap-2 mt-1">
                {item.year && (
                  <span className="text-xs text-slate-500">{item.year}</span>
                )}
                {item.matched && item.tmdb_id && (
                  <span className="text-xs text-emerald-400">TMDB #{item.tmdb_id}</span>
                )}
                {!item.matched && (
                  <button
                    onClick={() => handleMatch(item)}
                    className="text-xs text-emerald-400 hover:text-emerald-300 font-medium flex items-center gap-1"
                  >
                    <Search className="w-3 h-3" />
                    Click to match
                  </button>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {showMatchModal && selectedItem && (
        <MatchModal
          item={selectedItem}
          sourceId={sourceId}
          mediaType={mediaType}
          onClose={() => setShowMatchModal(false)}
          onComplete={handleMatchComplete}
        />
      )}
    </>
  )
}

export default PosterGrid
