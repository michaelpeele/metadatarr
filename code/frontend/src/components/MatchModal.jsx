import React, { useState, useEffect } from 'react'
import { X, Search, CheckCircle, Calendar, Star } from 'lucide-react'
import { searchMatches, createMatch } from '../api'

function MatchModal({ item, sourceId, mediaType, onClose, onComplete }) {
  const [searchQuery, setSearchQuery] = useState(item.title)
  const [searchYear, setSearchYear] = useState(item.year || '')
  const [searchProvider, setSearchProvider] = useState('')
  const [candidates, setCandidates] = useState([])
  const [loading, setLoading] = useState(false)
  const [selectedCandidate, setSelectedCandidate] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (searchQuery.length >= 2) {
      handleSearch()
    }
  }, [])

  const handleSearch = async () => {
    if (searchQuery.length < 2) return
    
    setLoading(true)
    try {
      const results = await searchMatches(searchQuery, mediaType, searchYear || undefined, searchProvider || undefined)
      setCandidates(results.candidates)
    } catch (err) {
      console.error('Search failed:', err)
      setError('Search failed: ' + (err.message || 'Please try again'))
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async () => {
    if (!selectedCandidate) return

    setSubmitting(true)
    try {
      await createMatch({
        source_id: sourceId,
        media_type: mediaType,
        local_title: item.title,
        local_year: item.year,
        local_folder_path: item.folder_path,
        tmdb_id: selectedCandidate.tmdb_id
      })
      onComplete()
    } catch (err) {
      console.error('Match creation failed:', err)
      setError('Failed to create match: ' + (err.message || 'Please try again'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSearch()
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-slate-800 rounded-lg border border-slate-700 w-full max-w-4xl max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-slate-700">
          <div>
            <h2 className="text-xl font-semibold text-slate-100">Match Media</h2>
            <p className="text-slate-400 text-sm mt-1">
              {item.title} {item.year && `(${item.year})`}
            </p>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-200 transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        {/* Search */}
        <div className="p-4 border-b border-slate-700">
          <div className="flex gap-2">
            <div className="flex-1">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Search by title..."
                className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
              />
            </div>
            <div className="w-28">
              <input
                type="number"
                value={searchYear}
                onChange={(e) => setSearchYear(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Year"
                className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
              />
            </div>
            <div className="w-40">
              <select
                value={searchProvider}
                onChange={(e) => setSearchProvider(e.target.value)}
                aria-label="Search provider"
                className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:border-emerald-500"
              >
                <option value="">Default (TMDB)</option>
                <option value="all">All providers</option>
                <option value="tmdb">TMDB</option>
                <option value="tvdb">TVDB</option>
                <option value="omdb">OMDb</option>
                <option value="anilist">AniList</option>
              </select>
            </div>
            <button
              onClick={handleSearch}
              disabled={loading || searchQuery.length < 2}
              className="px-6 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors flex items-center gap-2"
            >
              <Search className="w-4 h-4" />
              Search
            </button>
          </div>
        </div>

        {/* Results */}
        <div className="flex-1 overflow-y-auto p-4">
          {error && (
            <div className="mb-4 p-4 rounded-lg border border-red-500/50 bg-red-500/10 text-red-400 text-sm">
              {error}
            </div>
          )}
          {loading ? (
            <div className="flex items-center justify-center h-64">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-emerald-400"></div>
            </div>
          ) : candidates.length === 0 ? (
            <div className="text-center py-12">
              <Search className="w-12 h-12 text-slate-600 mx-auto mb-3" />
              <p className="text-slate-400">No results found</p>
              <p className="text-slate-500 text-sm mt-1">Try a different search query</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {candidates.map((candidate) => {
                const title = candidate.title
                const releaseDate = candidate.release_date || candidate.first_air_date
                const year = releaseDate ? new Date(releaseDate).getFullYear() : null
                const posterUrl = candidate.poster_path 
                  ? `https://image.tmdb.org/t/p/w342${candidate.poster_path}`
                  : null

                return (
                  <div
                    key={candidate.tmdb_id}
                    onClick={() => setSelectedCandidate(candidate)}
                    className={`flex gap-3 p-3 rounded-lg border cursor-pointer transition-all ${
                      selectedCandidate?.tmdb_id === candidate.tmdb_id
                        ? 'border-emerald-500 bg-emerald-500/10'
                        : 'border-slate-700 bg-slate-900 hover:border-slate-600'
                    }`}
                  >
                    {posterUrl ? (
                      <img
                        src={posterUrl}
                        alt={title}
                        className="w-20 h-30 object-cover rounded"
                      />
                    ) : (
                      <div className="w-20 h-30 bg-slate-700 rounded flex items-center justify-center">
                        <span className="text-slate-500 text-xs">No image</span>
                      </div>
                    )}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="font-medium text-slate-100 line-clamp-2">
                          {title}
                        </h3>
                        {selectedCandidate?.tmdb_id === candidate.tmdb_id && (
                          <CheckCircle className="w-5 h-5 text-emerald-400 flex-shrink-0" />
                        )}
                      </div>
                      {candidate.original_title && candidate.original_title !== title && (
                        <p className="text-slate-400 text-sm mt-1 line-clamp-1">
                          {candidate.original_title}
                        </p>
                      )}
                      <div className="flex items-center gap-3 mt-2 text-slate-400 text-sm">
                        {year && (
                          <span className="flex items-center gap-1">
                            <Calendar className="w-3 h-3" />
                            {year}
                          </span>
                        )}
                        {candidate.vote_average > 0 && (
                          <span className="flex items-center gap-1">
                            <Star className="w-3 h-3 fill-current text-yellow-400" />
                            {candidate.vote_average.toFixed(1)}
                          </span>
                        )}
                      </div>
                      {candidate.overview && (
                        <p className="text-slate-500 text-xs mt-2 line-clamp-2">
                          {candidate.overview}
                        </p>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-slate-700 flex items-center justify-between">
          <p className="text-slate-400 text-sm">
            {selectedCandidate ? 'Ready to confirm match' : 'Select a match from the results'}
          </p>
          <div className="flex gap-2">
            <button
              onClick={onClose}
              className="px-4 py-2 text-slate-400 hover:text-slate-200 transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleSubmit}
              disabled={!selectedCandidate || submitting}
              className="px-6 py-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition-colors"
            >
              {submitting ? 'Matching...' : 'Confirm Match'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default MatchModal
