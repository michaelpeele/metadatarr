import React, { useEffect, useRef, useState } from 'react'
import { Database } from 'lucide-react'
import { getBulkImportStatus } from '../api'

const POLL_MS = 1500

// Global banner shown while a bulk import runs. Polls status; renders only
// when a job is running or just finished (briefly, so completion is visible).
export default function ImportBanner({ onProgress }) {
  const [status, setStatus] = useState(null)
  const [dismissedJob, setDismissedJob] = useState(null)
  const lastCached = useRef(0)

  useEffect(() => {
    let mounted = true
    let timer = null

    const tick = async () => {
      try {
        const data = await getBulkImportStatus()
        if (!mounted) return
        setStatus(data)
        const cached = data?.cached || 0
        if (cached !== lastCached.current) {
          lastCached.current = cached
          onProgress?.(data)
        }
        if (!data?.running) {
          onProgress?.(data)
        }
      } catch {
        // Keep last known status; next tick retries.
      }
      if (mounted) timer = setTimeout(tick, POLL_MS)
    }

    tick()
    return () => {
      mounted = false
      if (timer) clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (!status || status.state === 'idle') return null
  if (!status.running && dismissedJob === status.job_id) return null

  const total = status.total || 0
  const processed = status.processed || 0
  const pct = total > 0 ? Math.min(100, Math.round((processed / total) * 100)) : 0

  return (
    <div
      className="bg-emerald-900/40 border-b border-emerald-700/60"
      role="status"
      aria-live="polite"
    >
      <div className="max-w-7xl mx-auto px-4 py-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="flex items-center gap-2 text-sm text-emerald-200">
            <Database className={`w-4 h-4 ${status.running ? 'animate-spin' : ''}`} />
            {status.running ? 'Loading metadata…' : 'Metadata import finished'}
          </span>
          <span className="text-xs text-emerald-300/90">
            {processed} / {total} · {status.cached} cached · {status.skipped} skipped
            {status.failed ? ` · ${status.failed} failed` : ''}
          </span>
          {status.current_item && status.running && (
            <span className="text-xs text-emerald-200/70 truncate max-w-md">
              {status.current_item}
            </span>
          )}
          {!status.running && (
            <button
              type="button"
              onClick={() => setDismissedJob(status.job_id)}
              className="ml-auto text-xs text-emerald-300 hover:text-emerald-100 underline"
            >
              Dismiss
            </button>
          )}
        </div>
        {status.running && total > 0 && (
          <div className="mt-2 h-1.5 bg-slate-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-emerald-400 transition-all duration-500"
              style={{ width: `${pct}%` }}
            />
          </div>
        )}
      </div>
    </div>
  )
}
